"""Cofre "anti-curioso": mostra as pastas marcadas com .oculto depois de digitar um PIN.

- O PIN vem da variável TUBEE_PIN ou de  <data>/pin.txt  (uma linha). Se não houver
  nenhum dos dois, a tela do cofre pede para criar um (e grava em pin.txt).
  Sem PIN, as pastas ocultas simplesmente nunca aparecem.
- Ao acertar, o navegador recebe um cookie assinado (HMAC) que expira sozinho.
- Trocar ou apagar o PIN invalida todos os cookies já emitidos.
- Depois de 5 erros seguidos, o PIN fica bloqueado por 1 minuto.

Não é segurança forte (o Tubee roda em HTTP, sem login). Serve para esconder de curiosos.
"""
import hashlib
import hmac
import os
import secrets
import threading
import time

from . import config

COOKIE = "tubee_vault"
MAX_FAILS = 5
COOLDOWN = 60  # segundos
MIN_PIN = 6  # tamanho mínimo ao criar um PIN pela tela (PINs já existentes continuam valendo)
FILE_TTL = 6 * 3600  # validade do link de "Reproduzir no app" (segundos)

_lock = threading.Lock()
_fails = 0
_blocked_until = 0.0
_secret: bytes | None = None


def _pin() -> str:
    if config.PIN:
        return config.PIN
    try:
        text = (config.DATA_DIR / "pin.txt").read_text(encoding="utf-8")
    except OSError:
        return ""
    for line in text.splitlines():
        if line.strip():
            return line.strip()
    return ""


def configured() -> bool:
    return bool(_pin())


def set_pin(pin: str) -> bool:
    """Cria o PIN em <data>/pin.txt. Só funciona enquanto ainda não existe PIN (variável ou arquivo)."""
    with _lock:
        if _pin():
            return False
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        fd = os.open(config.DATA_DIR / "pin.txt", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(pin + "\n")
        return True


def _secret_key() -> bytes:
    """Chave de assinatura dos cookies; criada na primeira vez em <data>/secret.key."""
    global _secret
    with _lock:
        if _secret is None:
            path = config.DATA_DIR / "secret.key"
            try:
                key = path.read_bytes()
            except OSError:
                key = b""
            if len(key) < 32:
                key = secrets.token_bytes(32)
                config.DATA_DIR.mkdir(parents=True, exist_ok=True)
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, "wb") as f:
                    f.write(key)
            _secret = key
        return _secret


def _sign(expires: int, pin: str) -> str:
    fingerprint = hashlib.sha256(pin.encode()).hexdigest()
    message = f"vault|{expires}|{fingerprint}".encode()
    return hmac.new(_secret_key(), message, hashlib.sha256).hexdigest()


def make_token(now: float | None = None) -> str:
    expires = int((now if now is not None else time.time()) + config.VAULT_TTL)
    return f"{expires}.{_sign(expires, _pin())}"


def verify_token(token: str | None, now: float | None = None) -> bool:
    pin = _pin()
    if not pin or not token:
        return False
    expires_text, _, signature = token.partition(".")
    if not expires_text.isdigit():
        return False
    expires = int(expires_text)
    if expires < (now if now is not None else time.time()):
        return False
    return hmac.compare_digest(signature.encode(), _sign(expires, pin).encode())


def _sign_file(video_id: str, expires: int) -> str:
    fingerprint = hashlib.sha256(_pin().encode()).hexdigest()
    message = f"file|{video_id}|{expires}|{fingerprint}".encode()
    return hmac.new(_secret_key(), message, hashlib.sha256).hexdigest()


def make_file_token(video_id: str, now: float | None = None) -> str:
    """Token para players externos (VLC, mpv...), que não enviam o cookie do cofre.
    Vale só para este vídeo e expira sozinho; trocar o PIN também o invalida."""
    expires = int((now if now is not None else time.time()) + FILE_TTL)
    return f"{expires}.{_sign_file(video_id, expires)}"


def verify_file_token(token: str | None, video_id: str, now: float | None = None) -> bool:
    if not token or not configured():
        return False
    expires_text, _, signature = token.partition(".")
    if not expires_text.isdigit():
        return False
    expires = int(expires_text)
    if expires < (now if now is not None else time.time()):
        return False
    return hmac.compare_digest(signature.encode(), _sign_file(video_id, expires).encode())


def attempt(candidate: str) -> str:
    """'ok', 'bad' (PIN errado) ou 'wait' (bloqueado por tentativas demais)."""
    global _fails, _blocked_until
    pin = _pin()
    with _lock:
        now = time.time()
        if now < _blocked_until:
            return "wait"
        if pin and hmac.compare_digest(candidate.strip().encode(), pin.encode()):
            _fails = 0
            return "ok"
        _fails += 1
        if _fails >= MAX_FAILS:
            _fails = 0
            _blocked_until = now + COOLDOWN
        return "bad"
