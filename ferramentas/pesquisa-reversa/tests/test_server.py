"""Unit and integration tests for the reverse image search server."""

from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from server import (
    CLOUDFLARED_SHA256,
    PublicMediaServer,
    ReverseSearchServer,
    ServerConfig,
    build_engines,
    build_tunnel_command,
    cleanup_expired_files,
    cloudflared_asset_name,
    detect_image_type,
    ensure_cloudflared,
    extract_tunnel_url,
    has_live_media,
    strip_image_metadata,
)

try:
    from PIL import Image
except ImportError:  # os testes de imagem precisam do Pillow (a imagem do container já traz)
    Image = None


def make_image(fmt: str = "PNG", gps: bool = False) -> bytes:
    """Imagem de verdade (opcionalmente com EXIF + GPS) para testar a limpeza de metadados."""
    img = Image.new("RGB", (8, 6), (200, 30, 30))
    kwargs = {}
    if gps:
        exif = Image.Exif()
        exif[0x010F] = "FabricanteSecreto"
        exif[0x8825] = {1: "S", 2: (22.0, 54.0, 0.0)}  # tag de GPS
        kwargs["exif"] = exif.tobytes()
    out = io.BytesIO()
    img.save(out, format=fmt, **kwargs)
    return out.getvalue()


SAMPLE_PNG = make_image("PNG") if Image else b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def build_multipart_body(field_name: str, filename: str, content_type: str, data: bytes) -> tuple[bytes, str]:
    """Build a multipart/form-data request body and its Content-Type header."""
    boundary = "----TestBoundary7MA4YWxkTrZu0gW"
    parts = [
        f"--{boundary}\r\n".encode("ascii"),
        f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\n'.encode("ascii"),
        f"Content-Type: {content_type}\r\n\r\n".encode("ascii"),
        data,
        f"\r\n--{boundary}--\r\n".encode("ascii"),
    ]
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


class TestHelpers(unittest.TestCase):
    def test_detect_image_type(self) -> None:
        self.assertEqual(detect_image_type(b"\xff\xd8\xff\xe0abc"), (".jpg", "image/jpeg"))
        self.assertEqual(detect_image_type(SAMPLE_PNG), (".png", "image/png"))
        self.assertEqual(detect_image_type(b"GIF89a..."), (".gif", "image/gif"))
        self.assertEqual(detect_image_type(b"RIFF1234WEBP"), (".webp", "image/webp"))
        self.assertIsNone(detect_image_type(b"not an image"))

    def test_build_engines_encodes_url(self) -> None:
        engines = build_engines("https://example.com/media/abc.png?x=1")
        self.assertEqual(len(engines), 6)
        lens = next(e for e in engines if e["id"] == "google_lens")
        self.assertIn("https%3A%2F%2Fexample.com%2Fmedia%2Fabc.png%3Fx%3D1", lens["url"])

    def test_cleanup_expired_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            upload_dir = Path(tmp)
            old_file = upload_dir / "old_image123.png"
            new_file = upload_dir / "new_image123.png"
            old_file.write_bytes(SAMPLE_PNG)
            new_file.write_bytes(SAMPLE_PNG)

            now = time.time()
            os.utime(old_file, (now - 100, now - 100))
            os.utime(new_file, (now - 5, now - 5))

            removed = cleanup_expired_files(upload_dir, ttl_seconds=60, now=now)
            self.assertEqual(removed, 1)
            self.assertFalse(old_file.exists())
            self.assertTrue(new_file.exists())

    def test_extract_tunnel_url_and_command(self) -> None:
        self.assertIsNone(extract_tunnel_url("Visit https://admin.localhost.run for more info"))
        self.assertEqual(
            extract_tunnel_url("tunneled with tls termination, https://abc123.lhr.life"),
            "https://abc123.lhr.life",
        )
        self.assertEqual(
            extract_tunnel_url("INF | https://random-words.trycloudflare.com |"),
            "https://random-words.trycloudflare.com",
        )
        self.assertIsNone(extract_tunnel_url("no url here"))

        cmd = build_tunnel_command("localhost.run", 8000)
        self.assertEqual(cmd[0], "ssh")
        self.assertIn("80:localhost:8000", cmd)
        self.assertIn("nokey@localhost.run", cmd)

    def test_cloudflared_asset_and_local_binary(self) -> None:
        self.assertEqual(cloudflared_asset_name("Linux", "x86_64"), "cloudflared-linux-amd64")
        self.assertEqual(cloudflared_asset_name("Linux", "aarch64"), "cloudflared-linux-arm64")
        with self.assertRaises(RuntimeError):
            cloudflared_asset_name("Linux", "riscv64")

        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = Path(tmp)
            fake_bin = bin_dir / "cloudflared"
            fake_bin.write_text("#!/bin/sh\n", encoding="utf-8")
            fake_bin.chmod(0o755)
            with patch("server.shutil.which", return_value=None), patch.dict(
                CLOUDFLARED_SHA256, {cloudflared_asset_name(): hashlib.sha256(fake_bin.read_bytes()).hexdigest()}
            ):
                self.assertEqual(ensure_cloudflared(bin_dir), str(fake_bin))


class TestServerEndpoints(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.config = ServerConfig(
            host="127.0.0.1",
            port=0,
            upload_dir=Path(self.temp_dir.name),
            ttl_seconds=60,
            max_file_size_bytes=1024,
        )
        self.server = ReverseSearchServer(("127.0.0.1", 0), self.config)
        self.port = self.server.server_port
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.temp_dir.cleanup()

    def _url(self, path: str) -> str:
        return f"http://127.0.0.1:{self.port}{path}"

    def test_index_and_health(self) -> None:
        with urlopen(self._url("/")) as resp:
            self.assertEqual(resp.status, 200)
            html = resp.read().decode("utf-8")
            self.assertIn("Pesquisa Reversa de Imagens", html)

        with urlopen(self._url("/api/health")) as resp:
            self.assertEqual(resp.status, 200)
            self.assertEqual(json.loads(resp.read()), {"status": "ok"})

        with urlopen(self._url("/api/status")) as resp:
            self.assertEqual(resp.status, 200)
            status_data = json.loads(resp.read())
            self.assertEqual(status_data["tunnel_status"], "disabled")

    def test_upload_fetch_and_delete(self) -> None:
        body, content_type = build_multipart_body("file", "test.png", "image/png", SAMPLE_PNG)
        req = Request(
            self._url("/api/upload"),
            data=body,
            headers={"Content-Type": content_type, "Content-Length": str(len(body))},
            method="POST",
        )
        with urlopen(req) as resp:
            self.assertEqual(resp.status, 201)
            data = json.loads(resp.read())

        self.assertTrue(data["is_local"])
        self.assertTrue(data["filename"].endswith(".png"))
        self.assertEqual(data["engines"], [])

        with urlopen(data["image_url"]) as media_resp:
            self.assertEqual(media_resp.status, 200)
            self.assertEqual(Image.open(io.BytesIO(media_resp.read())).size, (8, 6))

        del_req = Request(self._url(f"/api/media/{data['filename']}"), method="DELETE")
        with urlopen(del_req) as del_resp:
            self.assertEqual(json.loads(del_resp.read()), {"deleted": True})

        with self.assertRaises(HTTPError) as ctx:
            urlopen(data["image_url"])
        self.assertEqual(ctx.exception.code, 404)

    def test_rejects_invalid_image_and_oversized_payload(self) -> None:
        bad_body, bad_ct = build_multipart_body("file", "bad.txt", "text/plain", b"hello world")
        req = Request(
            self._url("/api/upload"),
            data=bad_body,
            headers={"Content-Type": bad_ct, "Content-Length": str(len(bad_body))},
            method="POST",
        )
        with self.assertRaises(HTTPError) as ctx:
            urlopen(req)
        self.assertEqual(ctx.exception.code, 415)

        big_png = SAMPLE_PNG + (b"\x00" * 2048)
        big_body, big_ct = build_multipart_body("file", "big.png", "image/png", big_png)
        req_big = Request(
            self._url("/api/upload"),
            data=big_body,
            headers={"Content-Type": big_ct, "Content-Length": str(len(big_body))},
            method="POST",
        )
        with self.assertRaises(HTTPError) as ctx_big:
            urlopen(req_big)
        self.assertEqual(ctx_big.exception.code, 413)

    def test_from_url_endpoint(self) -> None:
        payload = json.dumps({"url": "https://example.com/foto.jpg"}).encode("utf-8")
        req = Request(
            self._url("/api/from-url"),
            data=payload,
            headers={"Content-Type": "application/json", "Content-Length": str(len(payload))},
            method="POST",
        )
        with urlopen(req) as resp:
            self.assertEqual(resp.status, 200)
            data = json.loads(resp.read())
        self.assertFalse(data["is_local"])
        self.assertEqual(len(data["engines"]), 6)

    def test_upload_uses_dynamic_public_base_url(self) -> None:
        self.server.public_base_url = "https://abc123.lhr.life"
        body, content_type = build_multipart_body("file", "test.png", "image/png", SAMPLE_PNG)
        req = Request(
            self._url("/api/upload"),
            data=body,
            headers={"Content-Type": content_type, "Content-Length": str(len(body))},
            method="POST",
        )
        with self.assertRaises(HTTPError) as denied:
            urlopen(req)
        self.assertEqual(denied.exception.code, 403)
        self.assertEqual(list(self.config.upload_dir.iterdir()), [])
        req.add_header("X-Publish-Image", "yes")
        with urlopen(req) as resp:
            self.assertEqual(resp.status, 201)
            data = json.loads(resp.read())

        self.assertFalse(data["is_local"])
        self.assertTrue(data["image_url"].startswith("https://abc123.lhr.life/media/"))

    def test_upload_respects_forwarded_prefix(self) -> None:
        body, content_type = build_multipart_body("file", "test.png", "image/png", SAMPLE_PNG)
        req = Request(
            self._url("/api/upload"),
            data=body,
            headers={
                "Content-Type": content_type,
                "Content-Length": str(len(body)),
                "X-Forwarded-Host": "ferramentas.localhost:8080",
                "X-Forwarded-Prefix": "/pesquisa-reversa",
            },
            method="POST",
        )
        with urlopen(req) as resp:
            self.assertEqual(resp.status, 201)
            data = json.loads(resp.read())

        self.assertTrue(
            data["image_url"].startswith("http://ferramentas.localhost:8080/pesquisa-reversa/media/")
        )

    # --- segurança ---------------------------------------------------------
    def _upload(self, data: bytes, name: str = "foto.jpg", ctype: str = "image/jpeg", extra=None):
        body, content_type = build_multipart_body("file", name, ctype, data)
        headers = {"Content-Type": content_type, "Content-Length": str(len(body)), **(extra or {})}
        return Request(self._url("/api/upload"), data=body, headers=headers, method="POST")

    def test_upload_strips_exif_and_gps(self) -> None:
        original = make_image("JPEG", gps=True)
        self.assertTrue(Image.open(io.BytesIO(original)).getexif(), "foto de teste deveria ter EXIF")
        with urlopen(self._upload(original)) as resp:
            data = json.loads(resp.read())
        with urlopen(data["image_url"]) as media:
            published = media.read()
        self.assertFalse(Image.open(io.BytesIO(published)).getexif(), "EXIF/GPS não pode ser publicado")
        self.assertNotIn(b"FabricanteSecreto", published)

    def test_upload_refused_when_metadata_cannot_be_stripped(self) -> None:
        fake_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32  # cabeçalho certo, imagem quebrada
        with self.assertRaises(HTTPError) as ctx:
            urlopen(self._upload(fake_png, "x.png", "image/png"))
        self.assertEqual(ctx.exception.code, 422)
        self.assertEqual(list(Path(self.temp_dir.name).iterdir()), [], "nada pode ter sido guardado")

    def test_rejects_cross_site_post_and_delete(self) -> None:
        with self.assertRaises(HTTPError) as ctx:
            urlopen(self._upload(SAMPLE_PNG, "a.png", "image/png", {"Origin": "http://evil.example"}))
        self.assertEqual(ctx.exception.code, 403)
        with self.assertRaises(HTTPError) as ctx2:
            urlopen(Request(self._url("/api/media/abc.png"), method="DELETE",
                            headers={"Origin": "http://evil.example"}))
        self.assertEqual(ctx2.exception.code, 403)
        # o próprio site (Origin igual ao Host) continua funcionando
        same = {"Origin": f"http://127.0.0.1:{self.port}"}
        with urlopen(self._upload(SAMPLE_PNG, "a.png", "image/png", same)) as ok:
            self.assertEqual(ok.status, 201)

    def test_live_file_limit(self) -> None:
        server_cfg = ServerConfig(host="127.0.0.1", port=0, upload_dir=Path(self.temp_dir.name),
                                  ttl_seconds=60, max_file_size_bytes=1024 * 1024, max_live_files=1)
        self.server.config = server_cfg  # handler lê server.config a cada pedido
        with urlopen(self._upload(SAMPLE_PNG, "a.png", "image/png")) as first:
            self.assertEqual(first.status, 201)
        with self.assertRaises(HTTPError) as ctx:
            urlopen(self._upload(SAMPLE_PNG, "b.png", "image/png"))
        self.assertEqual(ctx.exception.code, 429)


class TestPublicMediaServer(unittest.TestCase):
    """O que o túnel expõe à internet: só imagens por nome, nada de página, upload ou apagar."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp_dir.name)
        self.config = ServerConfig(host="127.0.0.1", port=0, upload_dir=self.dir, ttl_seconds=60)
        self.server = PublicMediaServer(("127.0.0.1", 0), self.config)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        (self.dir / "abcDEF123.png").write_bytes(SAMPLE_PNG)

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.temp_dir.cleanup()

    def _req(self, path: str, method: str = "GET", data: bytes | None = None):
        url = f"http://127.0.0.1:{self.server.server_port}{path}"
        return urlopen(Request(url, method=method, data=data))

    def test_serves_media_with_noindex(self) -> None:
        with self._req("/media/abcDEF123.png") as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("noindex", resp.headers.get("X-Robots-Tag", ""))

    def test_nothing_else_is_exposed(self) -> None:
        for path, method, data in [
            ("/", "GET", None),
            ("/index.html", "GET", None),
            ("/api/status", "GET", None),
            ("/api/health", "GET", None),
            ("/api/upload", "POST", b"x"),
            ("/api/from-url", "POST", b"{}"),
            ("/api/media/abcDEF123.png", "DELETE", None),
        ]:
            with self.assertRaises(HTTPError, msg=f"{method} {path}") as ctx:
                self._req(path, method, data)
            self.assertEqual(ctx.exception.code, 404, f"{method} {path}")
        self.assertTrue((self.dir / "abcDEF123.png").exists(), "o DELETE público não pode apagar nada")


class TestTunnelLifecycle(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp_dir.name)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_tunnel_starts_idle_not_on_boot(self) -> None:
        cfg = ServerConfig(host="127.0.0.1", port=0, upload_dir=self.dir, tunnel="cloudflared")
        server = ReverseSearchServer(("127.0.0.1", 0), cfg)
        try:
            self.assertEqual(server.tunnel_status, "idle")
            self.assertIsNone(server._tunnel)
        finally:
            server.server_close()

    def test_has_live_media(self) -> None:
        self.assertFalse(has_live_media(self.dir, 60))
        (self.dir / "abc.png").write_bytes(b"x")
        self.assertTrue(has_live_media(self.dir, 60))
        self.assertFalse(has_live_media(self.dir, 60, now=time.time() + 120), "expirada não conta")

    def test_tunnel_stops_when_last_image_is_gone(self) -> None:
        class FakeTunnel:
            stopped = False

            def stop(self) -> None:
                self.stopped = True

        cfg = ServerConfig(host="127.0.0.1", port=0, upload_dir=self.dir, ttl_seconds=60, tunnel="cloudflared")
        server = ReverseSearchServer(("127.0.0.1", 0), cfg)
        try:
            fake = FakeTunnel()
            server._tunnel = fake
            server.tunnel_status, server.public_base_url = "ready", "https://x.trycloudflare.com"
            (self.dir / "abc.png").write_bytes(b"x")
            server.maybe_stop_tunnel()
            self.assertFalse(fake.stopped, "ainda há imagem publicada")
            (self.dir / "abc.png").unlink()
            server.maybe_stop_tunnel()
            self.assertTrue(fake.stopped)
            self.assertEqual((server.tunnel_status, server.public_base_url), ("idle", ""))
        finally:
            server.server_close()


class TestStripMetadata(unittest.TestCase):
    def test_gif_and_garbage_are_rejected(self) -> None:
        gif = b"GIF89a" + b"\x00" * 20
        with self.assertRaises(ValueError):
            strip_image_metadata(gif, ".gif")
        with self.assertRaises(ValueError):
            strip_image_metadata(b"nao sou imagem", ".jpg")

    def test_png_and_webp_roundtrip(self) -> None:
        for fmt, ext in (("PNG", ".png"), ("WEBP", ".webp")):
            out = strip_image_metadata(make_image(fmt), ext)
            self.assertEqual(Image.open(io.BytesIO(out)).size, (8, 6))


if __name__ == "__main__":
    unittest.main()
