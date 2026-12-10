"""PIN local e sessões revogáveis para as bibliotecas privadas."""

import hashlib
import hmac
import os
import secrets
import tempfile
import threading
import time

from . import config

COOKIE = "tubee_vault"
MIN_PIN = 6
MAX_FAILS = 5
COOLDOWN = 60
FILE_TTL = 30 * 60

_lock = threading.Lock()
_fails = 0
_blocked_until = 0.0
_sessions: dict[str, float] = {}
_links: dict[str, tuple[str, str, float]] = {}


def _digest(pin: str, salt: bytes) -> bytes:
    return hashlib.scrypt(pin.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)


def _pin_file():
    return config.DATA_DIR / "pin.hash"


def _legacy_pin() -> str:
    try:
        return (config.DATA_DIR / "pin.txt").read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return ""


def configured() -> bool:
    return bool(config.PIN or _pin_file().exists() or _legacy_pin())


def _write_pin(pin: str) -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    salt = secrets.token_bytes(16)
    serialized = f"{salt.hex()}:{_digest(pin, salt).hex()}\n"
    with tempfile.NamedTemporaryFile(mode="w", dir=config.DATA_DIR, delete=False) as file:
        temporary = file.name
        try:
            file.write(serialized)
            file.flush()
            os.fsync(file.fileno())
            os.replace(temporary, _pin_file())
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
    (config.DATA_DIR / "pin.txt").unlink(missing_ok=True)


def set_pin(pin: str) -> bool:
    with _lock:
        if configured():
            return False
        _write_pin(pin)
        return True


def _verify(pin: str) -> bool:
    if config.PIN:
        return hmac.compare_digest(pin.encode(), config.PIN.encode())
    try:
        salt, expected = _pin_file().read_text(encoding="utf-8").strip().split(":")
    except FileNotFoundError:
        legacy = _legacy_pin()
        if legacy and hmac.compare_digest(pin.encode(), legacy.encode()):
            _write_pin(pin)
            return True
        return False
    except (OSError, ValueError):
        return False
    try:
        return hmac.compare_digest(_digest(pin, bytes.fromhex(salt)), bytes.fromhex(expected))
    except ValueError:
        return False


def attempt(candidate: str) -> str:
    global _fails, _blocked_until
    with _lock:
        now = time.monotonic()
        if now < _blocked_until:
            return "wait"
        if len(candidate) <= 1024 and _verify(candidate.strip()):
            _fails = 0
            return "ok"
        _fails += 1
        if _fails >= MAX_FAILS:
            _fails = 0
            _blocked_until = now + COOLDOWN
        return "bad"


def _prune(now: float) -> None:
    for key in [key for key, expiry in _sessions.items() if expiry <= now]:
        del _sessions[key]
    for key in [key for key, (_, session, expiry) in _links.items()
                if expiry <= now or session not in _sessions]:
        del _links[key]


def make_token() -> str:
    with _lock:
        now = time.monotonic()
        _prune(now)
        token = secrets.token_urlsafe(24)
        _sessions[token] = now + config.VAULT_TTL
        return token


def verify_token(token: str | None) -> bool:
    with _lock:
        return _sessions.get(token, 0) > time.monotonic()


def revoke(token: str | None) -> None:
    with _lock:
        _sessions.pop(token, None)
        _prune(time.monotonic())


def make_file_token(video_id: str, session: str | None) -> str:
    with _lock:
        now = time.monotonic()
        _prune(now)
        if session not in _sessions:
            return ""
        for token, (video, owner, _) in _links.items():
            if video == video_id and owner == session:
                _links[token] = (video_id, session, now + FILE_TTL)
                return token
        token = secrets.token_urlsafe(24)
        _links[token] = (video_id, session, now + FILE_TTL)
        return token


def verify_file_token(token: str, video_id: str) -> bool:
    with _lock:
        now = time.monotonic()
        _prune(now)
        link = _links.get(token)
        if link is None or link[0] != video_id:
            return False
        _links[token] = (video_id, link[1], now + FILE_TTL)
        return True
