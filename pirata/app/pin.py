"""Arquivo local de PIN do Pirata, com migração do formato antigo."""

import hashlib
import hmac
import os
import secrets
import sys
import tempfile
from pathlib import Path


def _digest(pin: str, salt: bytes) -> bytes:
    return hashlib.scrypt(pin.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)


def fingerprint(directory: Path) -> str:
    for filename in ("pin.hash", "pin.txt"):
        try:
            return hashlib.sha256((directory / filename).read_bytes()).hexdigest()
        except FileNotFoundError:
            continue
    return ""


def store(directory: Path, pin: str) -> None:
    salt = secrets.token_bytes(16)
    path = directory / "pin.hash"
    with tempfile.NamedTemporaryFile(mode="w", dir=directory, delete=False) as file:
        temporary = Path(file.name)
        try:
            file.write(f"{salt.hex()}:{_digest(pin, salt).hex()}\n")
            file.flush()
            os.fsync(file.fileno())
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
    (directory / "pin.txt").unlink(missing_ok=True)


def verify(directory: Path, candidate: str) -> bool:
    if len(candidate) > 1024:
        return False
    try:
        salt, expected = (directory / "pin.hash").read_text(encoding="utf-8").strip().split(":")
        return hmac.compare_digest(_digest(candidate, bytes.fromhex(salt)), bytes.fromhex(expected))
    except FileNotFoundError:
        try:
            legacy = (directory / "pin.txt").read_text(encoding="utf-8").strip()
        except FileNotFoundError:
            return False
        if not legacy or not hmac.compare_digest(candidate.encode(), legacy.encode()):
            return False
        store(directory, candidate)
        return True
    except (OSError, ValueError):
        return False


if __name__ == "__main__":
    value = sys.stdin.read(1026).strip()
    if not 6 <= len(value) <= 1024:
        sys.exit("Use um PIN com 6 a 1024 caracteres.")
    store(Path(sys.argv[1]), value)
