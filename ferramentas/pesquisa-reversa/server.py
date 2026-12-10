"""Temporary image host and reverse image search launcher."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from email.parser import BytesParser
from email.policy import default as email_policy
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from typing import Any, Callable
from urllib.parse import quote, urlparse
from urllib.request import urlopen

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
MEDIA_FILENAME_RE = re.compile(r"^[A-Za-z0-9_-]+\.(jpg|png|gif|webp)$")

IMAGE_MIME_TYPES: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".webp": "image/webp",
}

LOCAL_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "::1"}
IGNORED_TUNNEL_HOSTS = {
    "localhost.run",
    "admin.localhost.run",
    "www.localhost.run",
    "docs.localhost.run",
    "api.localhost.run",
}
TUNNEL_URL_RE = re.compile(
    r"https://[a-zA-Z0-9.-]+\.(?:lhr\.life|localhost\.run|serveo\.net|serveousercontent\.com|trycloudflare\.com)"
)


@dataclass(frozen=True)
class ServerConfig:
    """Runtime configuration for the reverse image search server."""

    host: str = "0.0.0.0"
    port: int = 8000
    upload_dir: Path = BASE_DIR / "uploads"
    ttl_seconds: int = 1800
    max_file_size_bytes: int = 15 * 1024 * 1024
    public_base_url: str = ""
    tunnel: str = ""
    strip_metadata: bool = True  # tira EXIF/GPS antes de a imagem ir para a internet
    max_live_files: int = 50  # teto de imagens guardadas ao mesmo tempo

    @classmethod
    def from_env(cls) -> ServerConfig:
        """Build configuration from environment variables."""
        max_mb = int(os.environ.get("MAX_FILE_SIZE_MB", "15"))
        return cls(
            host=os.environ.get("HOST", "127.0.0.1"),
            port=int(os.environ.get("PORT", "8000")),
            upload_dir=Path(os.environ.get("UPLOAD_DIR", str(BASE_DIR / "uploads"))),
            ttl_seconds=int(os.environ.get("IMAGE_TTL_SECONDS", "1800")),
            max_file_size_bytes=max_mb * 1024 * 1024,
            public_base_url=os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/"),
            tunnel=os.environ.get("TUNNEL_PROVIDER", "").strip().lower(),
            strip_metadata=os.environ.get("STRIP_METADATA", "1").strip() != "0",
            max_live_files=int(os.environ.get("MAX_LIVE_FILES", "50")),
        )


def detect_image_type(data: bytes) -> tuple[str, str] | None:
    """Return (extension, mime_type) from image magic bytes, or None if unsupported."""
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg", "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png", "image/png"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return ".gif", "image/gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp", "image/webp"
    return None


def strip_image_metadata(data: bytes, ext: str) -> bytes:
    """Devolve a imagem SEM metadados (EXIF, GPS, modelo da câmera, miniatura embutida).

    Esta imagem vai ser publicada na internet para os buscadores, então nada de GPS de casa.
    Levanta ValueError se não conseguir: quem chama deve recusar, nunca publicar o original.
    GIF é recusado para evitar preservar metadados ou remover a animação.
    """
    if ext == ".gif":
        raise ValueError("GIF precisa ser convertido para PNG ou WebP antes de publicar")
    try:
        import io

        from PIL import Image, ImageOps
    except ImportError as exc:
        raise ValueError("Pillow não está instalado") from exc
    Image.MAX_IMAGE_PIXELS = 100_000_000  # proteção contra "bomba de descompressão"
    try:
        with Image.open(io.BytesIO(data)) as img:
            img = ImageOps.exif_transpose(img)  # aplica a rotação do EXIF antes de descartá-lo
            if img.mode == "P":
                img = img.convert("RGBA" if "transparency" in img.info else "RGB")
            clean = Image.frombytes(img.mode, img.size, img.tobytes())  # só pixels, sem info
            out = io.BytesIO()
            if ext == ".jpg":
                clean.convert("RGB").save(out, format="JPEG", quality=95, optimize=True)
            elif ext == ".png":
                clean.save(out, format="PNG", optimize=True)
            else:  # .webp
                clean.save(out, format="WEBP", quality=95)
            return out.getvalue()
    except Exception as exc:  # noqa: BLE001 - Pillow levanta vários tipos
        raise ValueError(f"não consegui limpar a imagem: {exc}") from exc


def has_live_media(upload_dir: Path, ttl_seconds: int, now: float | None = None) -> bool:
    """True se ainda existe alguma imagem que não expirou (o túnel só precisa existir enquanto isso)."""
    if not upload_dir.exists():
        return False
    current_time = now if now is not None else time.time()
    for path in upload_dir.iterdir():
        if not MEDIA_FILENAME_RE.match(path.name):
            continue
        try:
            if path.is_file() and current_time - path.stat().st_mtime <= ttl_seconds:
                return True
        except OSError:
            continue
    return False


def build_engines(image_url: str) -> list[dict[str, Any]]:
    """Build reverse image search URLs for the supported search engines."""
    encoded = quote(image_url, safe="")
    return [
        {
            "id": "google_lens",
            "name": "Google Lens",
            "description": "Melhor para objetos, produtos, lugares e texto.",
            "url": f"https://lens.google.com/uploadbyurl?url={encoded}",
            "primary": True,
        },
        {
            "id": "yandex",
            "name": "Yandex Images",
            "description": "Excelente para rostos, fotos recortadas e fontes originais.",
            "url": f"https://yandex.com/images/search?rpt=imageview&url={encoded}",
            "primary": True,
        },
        {
            "id": "bing",
            "name": "Bing Visual Search",
            "description": "Bom complemento para produtos, celebridades e imagens parecidas.",
            "url": f"https://www.bing.com/images/search?view=detailv2&iss=sbi&q=imgurl:{encoded}",
            "primary": True,
        },
        {
            "id": "tineye",
            "name": "TinEye",
            "description": "Focado em encontrar cópias exatas e a publicação mais antiga.",
            "url": f"https://tineye.com/search?url={encoded}",
            "primary": True,
        },
        {
            "id": "saucenao",
            "name": "SauceNAO",
            "description": "Especializado em ilustrações, anime, mangá e artes digitais.",
            "url": f"https://saucenao.com/search.php?url={encoded}",
            "primary": False,
        },
        {
            "id": "iqdb",
            "name": "IQDB",
            "description": "Busca em múltiplos repositórios de ilustrações.",
            "url": f"https://iqdb.org/?url={encoded}",
            "primary": False,
        },
    ]


def is_local_url(url: str) -> bool:
    """Return True if the URL points to a loopback or local-only host."""
    hostname = (urlparse(url).hostname or "").lower()
    return hostname in LOCAL_HOSTS


def cleanup_expired_files(upload_dir: Path, ttl_seconds: int, now: float | None = None) -> int:
    """Delete expired files in upload_dir and return the number of removed files."""
    if not upload_dir.exists():
        return 0
    current_time = now if now is not None else time.time()
    removed = 0
    for path in upload_dir.iterdir():
        if not path.is_file() or not MEDIA_FILENAME_RE.match(path.name):
            continue
        try:
            if current_time - path.stat().st_mtime > ttl_seconds:
                path.unlink(missing_ok=True)
                removed += 1
        except OSError:
            continue
    return removed


def extract_uploaded_bytes(content_type: str, body: bytes) -> bytes | None:
    """Extract raw image bytes from a multipart/form-data or direct image/* request body."""
    lower_ct = content_type.lower()
    if lower_ct.startswith("multipart/form-data"):
        raw_message = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("latin-1") + body
        message = BytesParser(policy=email_policy).parsebytes(raw_message)
        if not message.is_multipart():
            return None
        for part in message.iter_parts():
            if part.get_param("name", header="content-disposition") == "file":
                payload = part.get_payload(decode=True)
                return payload if isinstance(payload, bytes) else None
        return None
    if lower_ct.startswith("image/"):
        return body
    return None


class ReverseSearchServer(ThreadingHTTPServer):
    """Servidor PRIVADO (página, upload, apagar). Nunca é exposto ao túnel.

    O túnel público só enxerga o PublicMediaServer (abaixo), que entrega apenas /media/<nome>.
    E o túnel só existe enquanto há imagem publicada: liga no primeiro envio, desliga sozinho
    quando a última imagem some.
    """

    def __init__(self, server_address: tuple[str, int], config: ServerConfig) -> None:
        self.config = config
        self.public_base_url = config.public_base_url
        self.tunnel_provider = config.tunnel
        self.tunnel_status = (
            "ready" if config.public_base_url else ("idle" if config.tunnel else "disabled")
        )
        self._tunnel_lock = threading.Lock()
        self._tunnel: TunnelManager | None = None
        self._public_server: PublicMediaServer | None = None
        self.config.upload_dir.mkdir(parents=True, exist_ok=True)
        super().__init__(server_address, ReverseSearchHandler)

    # --- túnel sob demanda ------------------------------------------------
    def ensure_tunnel(self, timeout: float = 30.0) -> bool:
        """Liga o túnel se preciso e espera a URL pública. True se há URL pública pronta."""
        if not self.tunnel_provider or self.config.public_base_url:
            return bool(self.public_base_url)
        with self._tunnel_lock:
            if self._tunnel is None:
                try:
                    public = PublicMediaServer(("127.0.0.1", 0), self.config)
                    threading.Thread(target=public.serve_forever, name="public-media", daemon=True).start()
                    tunnel = TunnelManager(self.tunnel_provider, public.server_port,
                                           self._on_tunnel_url, self._on_tunnel_status)
                    tunnel.start()
                except (RuntimeError, OSError, ValueError) as exc:
                    print(f"Aviso: não foi possível iniciar o túnel: {exc}")
                    self.tunnel_status = "error"
                    if "public" in locals():
                        public.shutdown()
                        public.server_close()
                    return False
                self._public_server, self._tunnel = public, tunnel
                self.tunnel_status = "starting"
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.tunnel_status == "ready" and self.public_base_url:
                return True
            time.sleep(0.25)
        return False

    def _on_tunnel_url(self, url: str) -> None:
        self.public_base_url = url
        self.tunnel_status = "ready"
        print(f"Túnel público ativo ({self.tunnel_provider}): {url}")

    def _on_tunnel_status(self, status: str) -> None:
        self.tunnel_status = status

    def stop_tunnel(self) -> None:
        with self._tunnel_lock:
            if self._tunnel is None:
                return
            self._tunnel.stop()
            self._tunnel = None
            if self._public_server is not None:
                self._public_server.shutdown()
                self._public_server.server_close()
                self._public_server = None
            self.public_base_url = self.config.public_base_url
            self.tunnel_status = "idle"
            print("Túnel público desligado (não há mais imagens publicadas).")

    def maybe_stop_tunnel(self) -> None:
        if self._tunnel is not None and not has_live_media(self.config.upload_dir, self.config.ttl_seconds):
            self.stop_tunnel()


class PublicMediaServer(ThreadingHTTPServer):
    """O ÚNICO servidor que o túnel enxerga: só devolve imagens, e só por nome aleatório."""

    def __init__(self, server_address: tuple[str, int], config: ServerConfig) -> None:
        self.config = config
        super().__init__(server_address, PublicMediaHandler)


class ReverseSearchHandler(BaseHTTPRequestHandler):
    """Request handler for the reverse image search web app."""

    server: ReverseSearchServer
    timeout = 30  # segundos sem receber dados: derruba conexões paradas (slowloris)

    def _origin_ok(self) -> bool:
        """Anti-CSRF: um site qualquer aberto no navegador não pode enviar/apagar imagens aqui."""
        origin = self.headers.get("Origin")
        if origin is None:  # apps e curl não mandam Origin
            return self.headers.get("Sec-Fetch-Site") != "cross-site"
        host = (self.headers.get("X-Forwarded-Host") or self.headers.get("Host") or "").split(",")[0]
        return urlparse(origin).netloc.lower() == host.strip().lower()

    def log_message(self, format: str, *args: Any) -> None:
        """Keep server logs concise."""
        super().log_message(format, *args)

    def _send_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _send_error_json(self, status: HTTPStatus, message: str) -> None:
        self._send_json(status, {"error": message})

    def _resolve_base_url(self) -> str:
        if self.server.public_base_url:
            return self.server.public_base_url
        proto = self.headers.get("X-Forwarded-Proto", "http").split(",")[0].strip()
        host = (
            self.headers.get("X-Forwarded-Host")
            or self.headers.get("Host")
            or f"127.0.0.1:{self.server.server_port}"
        ).split(",")[0].strip()
        prefix = self.headers.get("X-Forwarded-Prefix", "").split(",")[0].strip().rstrip("/")
        if prefix and not prefix.startswith("/"):
            prefix = f"/{prefix}"
        return f"{proto}://{host}{prefix}"

    def _read_body(self, max_bytes: int) -> bytes | None:
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            self._send_error_json(HTTPStatus.LENGTH_REQUIRED, "Cabeçalho Content-Length obrigatório.")
            return None
        try:
            content_length = int(raw_length)
        except ValueError:
            self._send_error_json(HTTPStatus.BAD_REQUEST, "Content-Length inválido.")
            return None
        if content_length <= 0:
            self._send_error_json(HTTPStatus.BAD_REQUEST, "Corpo da requisição vazio.")
            return None
        if content_length > max_bytes:
            self._send_error_json(
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                f"Arquivo excede o limite de {self.server.config.max_file_size_bytes // (1024 * 1024)} MB.",
            )
            return None
        return self.rfile.read(content_length)

    def _resolve_media_path(self, prefix: str) -> Path | None:
        filename = self.path[len(prefix) :].split("?", 1)[0]
        if not MEDIA_FILENAME_RE.match(filename):
            return None
        return self.server.config.upload_dir / filename

    def _serve_media(self, send_body: bool) -> None:
        file_path = self._resolve_media_path("/media/")
        if file_path is None or not file_path.is_file():
            self._send_error_json(HTTPStatus.NOT_FOUND, "Imagem não encontrada ou expirada.")
            return
        if time.time() - file_path.stat().st_mtime > self.server.config.ttl_seconds:
            file_path.unlink(missing_ok=True)
            self._send_error_json(HTTPStatus.NOT_FOUND, "Imagem expirada.")
            return

        size = file_path.stat().st_size
        mime_type = IMAGE_MIME_TYPES.get(file_path.suffix, "application/octet-stream")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime_type)
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Robots-Tag", "noindex, noimageindex")
        self.end_headers()
        if send_body:
            self.wfile.write(file_path.read_bytes())

    def do_HEAD(self) -> None:
        path = self.path.split("?", 1)[0]
        if path.startswith("/media/"):
            self._serve_media(send_body=False)
            return
        self._send_error_json(HTTPStatus.NOT_FOUND, "Rota não encontrada.")

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            index_path = STATIC_DIR / "index.html"
            if not index_path.exists():
                self._send_error_json(HTTPStatus.NOT_FOUND, "Página inicial não encontrada.")
                return
            content = index_path.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
            return

        if path == "/favicon.ico":
            self.send_response(HTTPStatus.NO_CONTENT)
            self.end_headers()
            return

        if path == "/api/health":
            self._send_json(HTTPStatus.OK, {"status": "ok"})
            return

        if path == "/api/status":
            self._send_json(
                HTTPStatus.OK,
                {
                    "tunnel_provider": self.server.tunnel_provider,
                    "publication_enabled": bool(
                        self.server.tunnel_provider or self.server.public_base_url
                    ),
                    "tunnel_status": self.server.tunnel_status,
                    "public_base_url": self.server.public_base_url,
                },
            )
            return

        if path.startswith("/media/"):
            self._serve_media(send_body=True)
            return

        self._send_error_json(HTTPStatus.NOT_FOUND, "Rota não encontrada.")

    def do_POST(self) -> None:
        path = self.path.split("?", 1)[0]
        if not self._origin_ok():
            self._send_error_json(HTTPStatus.FORBIDDEN, "Pedido de outro site recusado.")
            return
        if path == "/api/upload":
            self._handle_upload()
            return
        if path == "/api/from-url":
            self._handle_from_url()
            return
        self._send_error_json(HTTPStatus.NOT_FOUND, "Rota não encontrada.")

    def do_DELETE(self) -> None:
        path = self.path.split("?", 1)[0]
        if not self._origin_ok():
            self._send_error_json(HTTPStatus.FORBIDDEN, "Pedido de outro site recusado.")
            return
        if not path.startswith("/api/media/"):
            self._send_error_json(HTTPStatus.NOT_FOUND, "Rota não encontrada.")
            return
        file_path = self._resolve_media_path("/api/media/")
        if file_path is None:
            self._send_error_json(HTTPStatus.BAD_REQUEST, "Nome de arquivo inválido.")
            return
        existed = file_path.exists()
        file_path.unlink(missing_ok=True)
        self.server.maybe_stop_tunnel()  # era a última imagem? então fecha o túnel já
        self._send_json(HTTPStatus.OK, {"deleted": existed})

    def _handle_upload(self) -> None:
        publish = bool(self.server.tunnel_provider or self.server.public_base_url)
        if publish and self.headers.get("X-Publish-Image") != "yes":
            self._send_error_json(HTTPStatus.FORBIDDEN, "Confirme a publicação temporária da imagem.")
            return
        # Allow a small overhead for multipart boundaries beyond the raw file size limit.
        body = self._read_body(self.server.config.max_file_size_bytes + 64 * 1024)
        if body is None:
            return

        content_type = self.headers.get("Content-Type", "")
        image_bytes = extract_uploaded_bytes(content_type, body)
        if image_bytes is None or not image_bytes:
            self._send_error_json(HTTPStatus.BAD_REQUEST, "Nenhuma imagem enviada no campo 'file'.")
            return

        if len(image_bytes) > self.server.config.max_file_size_bytes:
            self._send_error_json(
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                f"Imagem excede o limite de {self.server.config.max_file_size_bytes // (1024 * 1024)} MB.",
            )
            return

        detected = detect_image_type(image_bytes)
        if detected is None:
            self._send_error_json(
                HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
                "Formato não suportado. Use JPG, PNG, GIF ou WEBP.",
            )
            return

        ext, mime_type = detected

        live = sum(1 for p in self.server.config.upload_dir.iterdir() if MEDIA_FILENAME_RE.match(p.name))
        if live >= self.server.config.max_live_files:
            self._send_error_json(HTTPStatus.TOO_MANY_REQUESTS,
                                  "Imagens demais guardadas agora. Apague alguma ou espere expirar.")
            return

        if publish or self.server.config.strip_metadata:
            try:
                image_bytes = strip_image_metadata(image_bytes, ext)
            except ValueError:
                self._send_error_json(
                    HTTPStatus.UNPROCESSABLE_ENTITY,
                    "Não consegui remover os dados ocultos da foto (GPS, câmera). "
                    "Por segurança ela não foi publicada.",
                )
                return
            mime_type = IMAGE_MIME_TYPES[ext]

        filename = f"{secrets.token_urlsafe(16)}{ext}"
        target_path = self.server.config.upload_dir / filename
        target_path.write_bytes(image_bytes)

        if self.server.tunnel_provider and not self.server.ensure_tunnel():
            target_path.unlink(missing_ok=True)
            self.server.maybe_stop_tunnel()
            self._send_error_json(HTTPStatus.SERVICE_UNAVAILABLE, "Não consegui publicar a imagem.")
            return

        image_url = f"{self._resolve_base_url()}/media/{filename}"
        is_local = not publish or is_local_url(image_url)
        self._send_json(
            HTTPStatus.CREATED,
            {
                "filename": filename,
                "mime_type": mime_type,
                "size_bytes": len(image_bytes),
                "image_url": image_url,
                "is_local": is_local,
                "expires_in_seconds": self.server.config.ttl_seconds,
                "engines": [] if is_local else build_engines(image_url),
            },
        )

    def _handle_from_url(self) -> None:
        body = self._read_body(16 * 1024)
        if body is None:
            return
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_error_json(HTTPStatus.BAD_REQUEST, "JSON inválido.")
            return

        image_url = str(payload.get("url", "")).strip()
        parsed = urlparse(image_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            self._send_error_json(HTTPStatus.BAD_REQUEST, "Informe uma URL http:// ou https:// válida.")
            return

        self._send_json(
            HTTPStatus.OK,
            {
                "filename": None,
                "image_url": image_url,
                "is_local": is_local_url(image_url),
                "expires_in_seconds": None,
                "engines": build_engines(image_url),
            },
        )


class PublicMediaHandler(ReverseSearchHandler):
    """O que a internet vê pelo túnel: GET/HEAD de /media/<nome-aleatório>. Mais nada.

    Sem página, sem upload, sem apagar, sem /api/status: quem descobrir a URL do túnel
    não consegue usar o servidor, só buscar uma imagem cujo nome ele precisa adivinhar.
    """

    def do_GET(self) -> None:
        if self.path.split("?", 1)[0].startswith("/media/"):
            self._serve_media(send_body=True)
        else:
            self._send_error_json(HTTPStatus.NOT_FOUND, "Rota não encontrada.")

    def do_POST(self) -> None:
        self._send_error_json(HTTPStatus.NOT_FOUND, "Rota não encontrada.")

    def do_DELETE(self) -> None:
        self._send_error_json(HTTPStatus.NOT_FOUND, "Rota não encontrada.")

    def log_message(self, format: str, *args: Any) -> None:
        pass  # não registra os acessos dos buscadores


def extract_tunnel_url(line: str) -> str | None:
    """Extract a public HTTPS tunnel URL from tunnel CLI output."""
    for match in TUNNEL_URL_RE.finditer(line):
        url = match.group(0).rstrip("/")
        hostname = (urlparse(url).hostname or "").lower()
        if hostname not in IGNORED_TUNNEL_HOSTS:
            return url
    return None


def build_tunnel_command(provider: str, port: int) -> list[str]:
    """Return the subprocess command to expose localhost:<port> via the chosen provider."""
    if provider == "localhost.run":
        return [
            "ssh",
            "-o",
            "StrictHostKeyChecking=accept-new",
            "-o",
            "ServerAliveInterval=30",
            "-o",
            "ExitOnForwardFailure=yes",
            "-R",
            f"80:localhost:{port}",
            "nokey@localhost.run",
        ]
    if provider == "serveo":
        return [
            "ssh",
            "-o",
            "StrictHostKeyChecking=accept-new",
            "-o",
            "ServerAliveInterval=30",
            "-o",
            "ExitOnForwardFailure=yes",
            "-R",
            f"80:localhost:{port}",
            "serveo.net",
        ]
    if provider == "cloudflared":
        return ["cloudflared", "tunnel", "--no-autoupdate", "--url", f"http://localhost:{port}"]
    raise ValueError(f"Provedor de túnel desconhecido: {provider}")


CLOUDFLARED_VERSION = "2026.12.0"
CLOUDFLARED_SHA256 = {
    "cloudflared-linux-amd64": "55a73f40dfac9bee4a3bde83d8e8ff9364ba35816c4921adca949dc4fb9ba3ef",
    "cloudflared-linux-arm64": "113022beb797eb4bb1fa4a32f451aac7ea013dbfad1a55ee22b59c424bf2d373",
    "cloudflared-linux-armhf": "d69bf75407afdd5af9dc07404c84cf3eaceb5d5ce6f2c50282608bdfb070fe60",
}

CLOUDFLARED_ARCH_MAP: dict[str, str] = {
    "x86_64": "cloudflared-linux-amd64",
    "amd64": "cloudflared-linux-amd64",
    "aarch64": "cloudflared-linux-arm64",
    "arm64": "cloudflared-linux-arm64",
    "armv7l": "cloudflared-linux-armhf",
    "armhf": "cloudflared-linux-armhf",
}


def cloudflared_asset_name(system: str | None = None, machine: str | None = None) -> str:
    """Return the official cloudflared release asset filename for this host."""
    sys_name = (system or platform.system()).lower()
    arch_name = (machine or platform.machine()).lower()
    if sys_name != "linux":
        raise RuntimeError(f"Download automático do cloudflared suportado apenas em Linux (atual: {sys_name}).")
    asset = CLOUDFLARED_ARCH_MAP.get(arch_name)
    if asset is None:
        raise RuntimeError(f"Arquitetura não suportada para download automático do cloudflared: {arch_name}")
    return asset


def ensure_cloudflared(bin_dir: Path | None = None) -> str:
    """Return path to cloudflared, downloading it into bin_dir if missing."""
    existing = shutil.which("cloudflared")
    if existing:
        return existing

    target_dir = bin_dir or (BASE_DIR / "bin")
    local_bin = target_dir / "cloudflared"
    asset = cloudflared_asset_name()
    checksum = CLOUDFLARED_SHA256[asset]
    if local_bin.is_file() and os.access(local_bin, os.X_OK):
        with local_bin.open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() == checksum:
                return str(local_bin)

    url = f"https://github.com/cloudflare/cloudflared/releases/download/{CLOUDFLARED_VERSION}/{asset}"
    target_dir.mkdir(parents=True, exist_ok=True)
    print(f"Baixando cloudflared ({asset}) para {local_bin}...")
    try:
        with tempfile.NamedTemporaryFile(mode="w+b", dir=target_dir, delete=False) as out:
            tmp_path = Path(out.name)
            try:
                with urlopen(url, timeout=60) as resp:
                    shutil.copyfileobj(resp, out)
                out.seek(0)
                if hashlib.file_digest(out, "sha256").hexdigest() != checksum:
                    raise ValueError("Checksum SHA-256 divergente")
                tmp_path.chmod(0o755)
                tmp_path.replace(local_bin)
            finally:
                tmp_path.unlink(missing_ok=True)
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"Falha ao baixar cloudflared de {url}: {exc}") from exc

    return str(local_bin)


class TunnelManager:
    """Manage a background tunnel subprocess, auto-restarting if it drops."""

    def __init__(
        self,
        provider: str,
        port: int,
        on_url: Callable[[str], None],
        on_status: Callable[[str], None] | None = None,
    ) -> None:
        self.provider = provider
        self.port = port
        self.on_url = on_url
        self.on_status = on_status
        self._process: subprocess.Popen[str] | None = None
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._base_cmd: list[str] = []

    def start(self) -> None:
        """Resolve the tunnel binary and start the supervisor thread."""
        cmd = build_tunnel_command(self.provider, self.port)
        if self.provider == "cloudflared":
            cmd[0] = ensure_cloudflared()
        elif shutil.which(cmd[0]) is None:
            raise RuntimeError(f"Executável '{cmd[0]}' não encontrado no PATH.")

        self._base_cmd = cmd
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="tunnel-supervisor", daemon=True)
        self._thread.start()

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            if self.on_status:
                self.on_status("starting")
            try:
                self._process = subprocess.Popen(
                    self._base_cmd,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                )
            except OSError as exc:
                print(f"Aviso: falha ao iniciar túnel ({self.provider}): {exc}")
                if self.on_status:
                    self.on_status("error")
                if self._stop_event.wait(5):
                    break
                continue

            last_url: str | None = None
            if self._process.stdout:
                for line in self._process.stdout:
                    if self._stop_event.is_set():
                        break
                    url = extract_tunnel_url(line)
                    if url and url != last_url:
                        last_url = url
                        self.on_url(url)

            code = self._process.wait()
            if self._stop_event.is_set():
                break
            print(f"Túnel ({self.provider}) encerrado (código {code}); reconectando em 5s...")
            if self.on_status:
                self.on_status("error")
            if self._stop_event.wait(5):
                break

    def stop(self) -> None:
        """Terminate the tunnel subprocess and stop reconnecting."""
        self._stop_event.set()
        if self._process and self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self._process.kill()


def start_cleanup_worker(
    config: ServerConfig,
    stop_event: threading.Event,
    on_tick: Callable[[], None] | None = None,
) -> threading.Thread:
    """Start a background thread that periodically removes expired uploaded images."""

    def _worker() -> None:
        while not stop_event.wait(60):
            cleanup_expired_files(config.upload_dir, config.ttl_seconds)
            if on_tick:
                on_tick()

    thread = threading.Thread(target=_worker, name="upload-cleanup", daemon=True)
    thread.start()
    return thread


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for the server."""
    parser = argparse.ArgumentParser(description="Servidor de pesquisa reversa de imagens")
    parser.add_argument("--port", type=int, default=None, help="Porta HTTP (padrão: 8000 ou $PORT)")
    parser.add_argument("--ttl", type=int, default=None, help="Expiração das imagens em segundos (padrão: 1800)")
    parser.add_argument(
        "--tunnel",
        nargs="?",
        const="cloudflared",
        default=None,
        choices=["cloudflared", "serveo", "localhost.run"],
        help="Habilita o túnel público sob demanda (padrão: cloudflared)",
    )
    return parser.parse_args()


def main() -> None:
    """Run the reverse image search server until interrupted."""
    args = parse_args()
    base_config = ServerConfig.from_env()
    config = ServerConfig(
        host=base_config.host,
        port=args.port if args.port is not None else base_config.port,
        upload_dir=base_config.upload_dir,
        ttl_seconds=args.ttl if args.ttl is not None else base_config.ttl_seconds,
        max_file_size_bytes=base_config.max_file_size_bytes,
        public_base_url=base_config.public_base_url,
        tunnel=args.tunnel if args.tunnel is not None else base_config.tunnel,
    )
    cleanup_expired_files(config.upload_dir, config.ttl_seconds)

    stop_event = threading.Event()

    server = ReverseSearchServer((config.host, config.port), config)
    start_cleanup_worker(config, stop_event, on_tick=server.maybe_stop_tunnel)
    print(f"Servidor rodando em http://localhost:{config.port} (TTL={config.ttl_seconds}s)")
    if config.tunnel:
        print(f"Túnel público ({config.tunnel}) sob demanda: liga no primeiro envio e "
              "desliga quando não houver mais imagens publicadas.")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nEncerrando servidor...")
    finally:
        stop_event.set()
        server.stop_tunnel()
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
