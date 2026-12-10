"""Exercita a API real dos cofres com mídias geradas no teste."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import wave
import zlib

PIN = "654321"


def png():
    def chunk(name, data):
        crc = zlib.crc32(name + data)
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", crc)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\0\xff\0\0"))
            + chunk(b"IEND", b""))


def request(port, path, *, cookie="", payload=None):
    headers = {"Cookie": cookie} if cookie else {}
    body = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(payload).encode()
    req = Request(f"http://127.0.0.1:{port}{path}", body, headers)
    try:
        response = urlopen(req, timeout=10)
    except HTTPError as exc:
        response = exc
    with response:
        return response.status, response.headers, response.read()


@contextmanager
def server(env):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        fd = listener.fileno()
        process = subprocess.Popen(
            [sys.executable, "-B", "-m", "uvicorn", "app.main:app", "--fd", str(fd), "--no-access-log"],
            env={**os.environ, **env}, pass_fds=(fd,),
        )
    try:
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            try:
                if request(port, "/")[0] == 200:
                    break
            except OSError:
                if process.poll() is not None:
                    raise
            time.sleep(.1)
        else:
            raise RuntimeError("A API de teste demorou para responder.")
        yield lambda path, **kwargs: request(port, path, **kwargs)
    finally:
        process.terminate()
        process.wait(timeout=10)


def write_track(directory, *, embedded=False, external=False, private=False):
    from mutagen.id3 import APIC
    from mutagen.wave import WAVE

    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "faixa.wav"
    with wave.open(str(path), "wb") as wav:
        wav.setparams((1, 2, 8000, 800, "NONE", "not compressed"))
        wav.writeframes(bytes(1600))
    if embedded:
        song = WAVE(path)
        song.add_tags()
        song.tags.add(APIC(mime="image/png", type=3, desc="Cover", data=png()))
        song.save()
    if external:
        (directory / "cover.png").write_bytes(png())
    if private:
        (directory / ".privado").touch()


class VaultAssets(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        root = Path(directory)
        self.library, self.extra, self.data = [root / name for name in ("library", "extra", "data")]
        for path in (self.library, self.extra, self.data):
            path.mkdir()
        (self.data / "pin.txt").write_text(PIN + "\n", encoding="ascii")

    def get_json(self, api, path, **kwargs):
        code, _, body = api(path, **kwargs)
        self.assertEqual(code, 200, path)
        return json.loads(body)

    def unlock(self, api, path):
        code, headers, _ = api(path, payload={"pin": PIN})
        self.assertEqual(code, 200)
        return headers["Set-Cookie"].split(";", 1)[0]

    def check_private_asset(self, api, path, cookie, media_type):
        self.assertEqual(api(path)[0], 404)
        code, headers, body = api(path, cookie=cookie)
        self.assertEqual(code, 200, path)
        self.assertEqual(headers.get("Content-Type"), media_type)
        self.assertEqual(headers.get("Cache-Control"), "no-store")
        return body

    @unittest.skipUnless(os.getenv("REDE_OFF_TEST_APP") == "pirata", "usa imagem do Pirata")
    def test_pirata_covers_and_cache(self):
        write_track(self.library / "Cofre" / "Embutida", embedded=True, private=True)
        write_track(self.library / "Misto" / "Público")
        write_track(self.library / "Misto" / "Privado", embedded=True, private=True)
        write_track(self.library / "Público" / "Com capa", embedded=True)
        write_track(self.extra / "Extra embutido" / "Álbum", embedded=True)
        write_track(self.extra / "Extra arquivo" / "Álbum", external=True)
        write_track(self.extra / "Avulsa", embedded=True)

        env = {"MUSIC_DIR": str(self.library), "MUSIC_EXTRA_DIR": str(self.extra),
               "DATA_DIR": str(self.data), "AUTO_SCAN_SECONDS": "0"}
        with server(env) as api:
            self.assertEqual(self.get_json(api, "/api/rescan", payload={})["tracks"], 7)
            public = self.get_json(api, "/api/artists")
            self.assertEqual({artist["name"]: artist["cov"] for artist in public}, {"Público": 1, "Misto": 0})
            cookie = self.unlock(api, "/api/unlock")
            paths = []
            public_album = None
            for artist in self.get_json(api, "/api/artists", cookie=cookie):
                if artist["priv"]:
                    self.assertEqual(artist["cov"], 1)
                    paths.append(f"/api/cover/artist/{artist['id']}")
                artist_detail = self.get_json(api, f"/api/artists/{artist['id']}", cookie=cookie)
                for album in artist_detail["albums"]:
                    if album["priv"]:
                        self.assertEqual(album["cov"], 1)
                        detail = self.get_json(api, f"/api/albums/{album['id']}", cookie=cookie)
                        self.assertTrue(all(track["cov"] == 1 for track in detail["tracks"]))
                        paths.append(f"/api/cover/album/{album['id']}")
                    elif album["cov"]:
                        public_album = album["id"]
            self.assertEqual(len(paths), 9)
            self.assertIsNotNone(public_album)
            code, headers, body = api(f"/api/cover/album/{public_album}")
            self.assertEqual((code, body), (200, png()))
            self.assertIn("max-age", headers["Cache-Control"])
            for path in paths:
                with self.subTest(path=path):
                    self.assertEqual(self.check_private_asset(api, path, cookie, "image/png"), png())
            cache = self.data / "covers"
            self.assertEqual({file.name for file in cache.iterdir() if file.suffix != ".none"}, {f"{public_album}.png"})
            self.assertEqual(api("/api/lock", cookie=cookie, payload={})[0], 200)
            for path in paths:
                self.assertEqual(api(path, cookie=cookie)[0], 404)

    @unittest.skipUnless(os.getenv("REDE_OFF_TEST_APP") == "tubee", "usa imagem do Tubee")
    def test_tubee_thumbnail_and_cache(self):
        hidden = self.library / "cofre"
        hidden.mkdir()
        (hidden / ".oculto").touch()
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                        "color=blue:s=320x180:d=1", "-c:v", "libx264", str(hidden / "vídeo.mp4")], check=True)
        env = {"TUBEE_VIDEOS_DIR": str(self.library), "TUBEE_VIDEOS_EXTRA_DIR": str(self.extra),
               "TUBEE_DATA_DIR": str(self.data), "TUBEE_PIN": ""}
        with server(env) as api:
            self.assertEqual(self.get_json(api, "/api/home")["categories"], [])
            cookie = self.unlock(api, "/api/vault/unlock")
            categories = self.get_json(api, "/api/home", cookie=cookie)["categories"]
            self.assertEqual(len(categories), 1)
            thumb_id = categories[0]["thumb_id"]
            path = f"/thumb/{thumb_id}"
            jpeg = self.check_private_asset(api, path, cookie, "image/jpeg")
            self.assertTrue(jpeg.startswith(b"\xff\xd8") and jpeg.endswith(b"\xff\xd9"))
            self.assertEqual(api(path, cookie=cookie)[2], jpeg)
            self.assertFalse(list((self.data / "cache").rglob("*")))
            self.assertEqual(api("/api/vault/lock", cookie=cookie, payload={})[0], 200)
            self.assertEqual(api(path, cookie=cookie)[0], 404)


if __name__ == "__main__":
    unittest.main(verbosity=2)
