"""Cliente HTTP para a API JSON da Rádio Pirata (radiox)."""
from __future__ import annotations

import http.cookiejar
import json
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


class PirataError(RuntimeError):
    """Erro de comunicação com o servidor local da Rádio Pirata."""


def _default_base_url() -> str:
    env_file = Path(__file__).resolve().parent.parent / ".env"
    port = "8090"
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if line.startswith("PORT="):
                val = line.split("=", 1)[1].strip().strip("\"'")
                if val.isdigit():
                    port = val
                break
    return f"http://127.0.0.1:{port}"


class PirataClient:
    def __init__(self, base_url: str | None = None):
        self.base_url = (base_url or _default_base_url()).rstrip("/")
        self.cookies = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cookies))

    def url(self, path: str) -> str:
        return f"{self.base_url}{path}"

    def _request(self, method: str, path: str, body: dict | None = None, timeout: float = 8.0):
        data = None
        headers = {"Accept": "application/json"}
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.url(path), data=data, headers=headers, method=method)
        try:
            with self.opener.open(req, timeout=timeout) as resp:
                raw = resp.read()
                if not raw:
                    return {}
                return json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as e:
            raise PirataError(f"HTTP {e.code} em {path}") from e
        except urllib.error.URLError as e:
            raise PirataError(
                f"Não foi possível conectar em {self.base_url}. O servidor da Rádio Pirata está ligado?"
            ) from e

    def get_bytes(self, path: str, timeout: float = 4.0) -> bytes | None:
        req = urllib.request.Request(self.url(path), method="GET")
        try:
            with self.opener.open(req, timeout=timeout) as resp:
                return resp.read()
        except Exception:
            return None

    def state(self) -> dict:
        return self._request("GET", "/api/state")

    def unlock(self, pin: str) -> dict:
        return self._request("POST", "/api/unlock", {"pin": pin})

    def lock(self) -> dict:
        return self._request("POST", "/api/lock", {})

    def artists(self) -> list[dict]:
        return self._request("GET", "/api/artists")

    def artist(self, artist_id: str) -> dict:
        return self._request("GET", f"/api/artists/{urllib.parse.quote(artist_id, safe='')}")

    def album(self, album_id: str) -> dict:
        return self._request("GET", f"/api/albums/{urllib.parse.quote(album_id, safe='')}")

    def search(self, query: str) -> dict:
        q = urllib.parse.quote(query)
        return self._request("GET", f"/api/search?q={q}")

    def rescan(self) -> dict:
        return self._request("POST", "/api/rescan", {})

    def playlists(self) -> list[dict]:
        return self._request("GET", "/api/playlists")

    def playlist(self, pid: int) -> dict:
        return self._request("GET", f"/api/playlists/{pid}")

    def cover_path(self, kind: str, item_id: str) -> str:
        return f"/api/cover/{urllib.parse.quote(kind, safe='')}/{urllib.parse.quote(item_id, safe='')}"

    def stream_url(self, track_id: str) -> str:
        return self.url(f"/api/stream/{urllib.parse.quote(track_id, safe='')}")

    def cookie_header(self) -> str:
        return "; ".join(f"{c.name}={c.value}" for c in self.cookies if c.value)
