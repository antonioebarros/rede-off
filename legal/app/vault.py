"""Cofre do Livrex: esconde pastas marcadas com `.privado` até o PIN ser digitado.

É uma proteção "anti curioso" (celular emprestado, alguém olhando a tela), não um cofre
de verdade: os arquivos continuam sem criptografia na pasta de livros.

O PIN só pode ser definido por quem tem acesso ao terminal do PC (`./livrex.sh pin`),
assim ninguém na rede consegue criar um PIN próprio e abrir o cofre.
Guarda em /data/vault.json o hash do PIN (scrypt) e um identificador de configuração.
Trocar ou remover o PIN invalida todas as sessões abertas.
"""
import hashlib
import hmac
import json
import os
import secrets
import sys
import threading
import time
from pathlib import Path

FILE = Path(os.environ.get("LIVREX_DATA_DIR", "/data")) / "vault.json"
SESSION_SECONDS = 4 * 3600
PIN_MIN, PIN_MAX = 4, 12

_lock = threading.Lock()
_fails = 0
_blocked_until = 0.0
_sessions: dict[str, tuple[float, str]] = {}


def _load():
    try:
        return json.loads(FILE.read_text())
    except (OSError, ValueError):
        return None


def _hash(pin: str, salt: bytes) -> bytes:
    return hashlib.scrypt(pin.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)


def configured() -> bool:
    return _load() is not None


def valid_pin_format(pin: str) -> bool:
    return pin.isascii() and pin.isdigit() and PIN_MIN <= len(pin) <= PIN_MAX


def set_pin(pin: str) -> None:
    if not valid_pin_format(pin):
        raise ValueError(f"O PIN precisa ter de {PIN_MIN} a {PIN_MAX} números.")
    salt = secrets.token_bytes(16)
    data = {"salt": salt.hex(), "hash": _hash(pin, salt).hex(), "key": secrets.token_hex(32)}
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data))
    os.chmod(tmp, 0o600)
    tmp.replace(FILE)


def remove_pin() -> None:
    FILE.unlink(missing_ok=True)


def _verify(pin: str) -> bool:
    cfg = _load()
    if cfg is None or not valid_pin_format(pin):
        return False
    return hmac.compare_digest(_hash(pin, bytes.fromhex(cfg["salt"])), bytes.fromhex(cfg["hash"]))


def attempt(pin: str):
    """Confere o PIN com freio contra tentativas em sequência.

    Retorna ("ok", 0), ("bad", 0) ou ("wait", segundos).
    Depois de 5 erros seguidos espera 30 s, depois 60 s, 120 s... (máximo 15 min).
    """
    global _fails, _blocked_until
    with _lock:
        now = time.time()
        if now < _blocked_until:
            return "wait", int(_blocked_until - now) + 1
        if _verify(pin):
            _fails = 0
            return "ok", 0
        _fails += 1
        if _fails >= 5:
            _blocked_until = now + min(900, 30 * 2 ** (_fails - 5))
        return "bad", 0


def make_token() -> str:
    key = _load()["key"]
    with _lock:
        now = time.monotonic()
        for token in [token for token, (expiry, _) in _sessions.items() if expiry <= now]:
            del _sessions[token]
        token = secrets.token_urlsafe(24)
        _sessions[token] = (now + SESSION_SECONDS, key)
        return token


def valid_token(token: str | None) -> bool:
    cfg = _load()
    with _lock:
        session = _sessions.get(token)
        return bool(cfg and session and session[0] > time.monotonic() and session[1] == cfg["key"])


def revoke(token: str | None) -> None:
    with _lock:
        _sessions.pop(token, None)


# Uso pelo terminal (chamado por ./livrex.sh): python -m app.vault set|remove|status
if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "status"
    if action == "set":
        try:
            set_pin(sys.stdin.readline().strip())
        except ValueError as err:
            print(err, file=sys.stderr)
            sys.exit(1)
        print("PIN definido.")
    elif action == "remove":
        remove_pin()
        print("PIN removido. As pastas com .privado ficam ocultas até você definir outro PIN.")
    elif action == "status":
        print("com PIN" if configured() else "sem PIN")
    else:
        print("uso: python -m app.vault set|remove|status", file=sys.stderr)
        sys.exit(2)
