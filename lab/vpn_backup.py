"""Leitura e gravação do backup criptografado das chaves do WireGuard."""

import base64
import ipaddress
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def _gpg(*args: str, data: bytes | None = None) -> bytes:
    if not shutil.which("gpg"):
        raise ValueError("Instale o GnuPG e o pinentry para usar backups criptografados.")
    env = os.environ.copy()
    if sys.stdin.isatty():
        env["GPG_TTY"] = os.ttyname(sys.stdin.fileno())
    result = subprocess.run(
        ["gpg", "--no-symkey-cache", *args], input=data, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, env=env,
    )
    if result.returncode:
        raise ValueError(result.stderr.decode(errors="replace").strip() or "Falha no GnuPG.")
    return result.stdout


def encrypt(source: Path, target: Path) -> None:
    encrypt_bytes(source.read_bytes(), target)


def encrypt_bytes(source: bytes, target: Path) -> None:
    encrypted = _gpg("--output", "-", "--cipher-algo", "AES256", "--symmetric", data=source)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            file.write(encrypted)
            file.flush()
            os.fsync(file.fileno())
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)


def decrypt(source: Path) -> bytes:
    return _gpg("--decrypt", str(source.resolve()))


def read(source: Path, network: str) -> dict:
    raw = decrypt(source) if source.suffix == ".gpg" else source.read_bytes()
    state = json.loads(raw)
    validate(state, network)
    return state


def _valid_key(value: str) -> bool:
    return (isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9+/]{43}=", value)
            and len(base64.b64decode(value, validate=True)) == 32)


def validate(state: dict, network: str) -> None:
    if not isinstance(state, dict):
        raise ValueError("Estado da VPN inválido.")
    ipaddress.IPv4Address(state.get("endpoint"))
    port = state.get("port")
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("Porta da VPN inválida.")
    if not all(_valid_key(state.get(field)) for field in ("server_private", "server_public")):
        raise ValueError("Chave de servidor inválida.")
    peers = state.get("peers")
    if not isinstance(peers, dict) or len(peers) > 253:
        raise ValueError("Lista de aparelhos inválida.")
    ips = set()
    for name, peer in peers.items():
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name) or not isinstance(peer, dict):
            raise ValueError("Aparelho inválido.")
        ip = ipaddress.IPv4Address(peer.get("ip"))
        if (not str(ip).startswith(network + ".") or not 2 <= ip.packed[-1] <= 254 or ip in ips
                or not all(_valid_key(peer.get(field)) for field in ("private", "public", "psk"))):
            raise ValueError(f"Configuração inválida para o aparelho {name}.")
        ips.add(ip)
