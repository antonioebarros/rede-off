"""Cliente HTTP para conversar com o servidor local do Tubee."""
from __future__ import annotations

import http.cookiejar
import json
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


def detect_tubee_url() -> str:
    env_file = Path(__file__).resolve().parent.parent / ".env"
    port = "8000"
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("TUBEE_PORT="):
                val = line.split("=", 1)[1].strip()
                if val.isdigit():
                    port = val
    return f"http://127.0.0.1:{port}"


class TubeeError(Exception):
    def __init__(self, message: str, status: int = 0):
        super().__init__(message)
        self.status = status


class TubeeClient:
    def __init__(self, base_url: str | None = None):
        self.base_url = (base_url or detect_tubee_url()).rstrip("/")
        self.cookies = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cookies)
        )

    def url(self, path: str) -> str:
        if path.startswith("http://") or path.startswith("https://"):
            return path
        return f"{self.base_url}{path}"

    def _request(
        self,
        method: str,
        path: str,
        body: dict | None = None,
        raw_body: bytes | None = None,
        content_type: str | None = None,
        timeout: float = 8.0,
    ):
        if raw_body is not None:
            data = raw_body
            headers = {"Accept": "application/json", "Content-Type": content_type or "application/octet-stream"}
        else:
            data = json.dumps(body).encode("utf-8") if body is not None else None
            headers = {"Accept": "application/json"}
            if data is not None:
                headers["Content-Type"] = "application/json"

        req = urllib.request.Request(
            self.url(path), data=data, headers=headers, method=method
        )
        try:
            with self.opener.open(req, timeout=timeout) as resp:
                raw = resp.read()
                if not raw:
                    return None
                return json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = f"Erro HTTP {e.code}"
            try:
                payload = json.loads(e.read().decode("utf-8", "replace"))
                if isinstance(payload, dict) and payload.get("detail"):
                    detail = str(payload["detail"])
            except Exception:
                pass
            raise TubeeError(detail, status=e.code) from e
        except urllib.error.URLError as e:
            raise TubeeError(f"Não foi possível conectar ao Tubee ({e.reason}).") from e

    def get_bytes(self, path: str, timeout: float = 6.0) -> bytes | None:
        req = urllib.request.Request(self.url(path))
        try:
            with self.opener.open(req, timeout=timeout) as resp:
                return resp.read()
        except Exception:
            return None

    def home(self) -> dict:
        return self._request("GET", "/api/home")

    def category(self, cat_id: str) -> dict:
        return self._request("GET", f"/api/c/{urllib.parse.quote(cat_id)}")

    def category_mediainfo(self, cat_id: str) -> dict:
        return self._request("GET", f"/api/c/{urllib.parse.quote(cat_id)}/mediainfo", timeout=25.0)

    def save_category_meta(self, cat_id: str, meta: dict) -> dict:
        return self._request("PUT", f"/api/c/{urllib.parse.quote(cat_id)}/meta", body=meta)

    def upload_category_art(self, cat_id: str, kind: str, data: bytes) -> dict:
        return self._request(
            "PUT",
            f"/api/c/{urllib.parse.quote(cat_id)}/art/{urllib.parse.quote(kind)}",
            raw_body=data,
            content_type="application/octet-stream",
            timeout=15.0,
        )

    def delete_category_art(self, cat_id: str, kind: str) -> dict:
        return self._request(
            "DELETE",
            f"/api/c/{urllib.parse.quote(cat_id)}/art/{urllib.parse.quote(kind)}",
        )

    def search(self, q: str) -> dict:
        qs = urllib.parse.urlencode({"q": q})
        return self._request("GET", f"/api/search?{qs}")

    def video(self, video_id: str) -> dict:
        return self._request("GET", f"/api/video/{urllib.parse.quote(video_id)}")

    def refresh(self) -> dict:
        return self._request("POST", "/api/refresh", timeout=20.0)

    def save_progress(self, video_id: str, position: float, duration: float) -> None:
        try:
            self._request(
                "POST",
                f"/api/progress/{urllib.parse.quote(video_id)}",
                body={"position": position, "duration": duration},
                timeout=3.0,
            )
        except TubeeError:
            pass

    def mark_watched(self, video_id: str, duration: float = 0.0) -> None:
        self._request(
            "POST",
            f"/api/progress/{urllib.parse.quote(video_id)}/watched",
            body={"duration": duration},
            timeout=5.0,
        )

    def clear_progress(self, video_id: str) -> None:
        self._request("DELETE", f"/api/progress/{urllib.parse.quote(video_id)}", timeout=5.0)

    def unlock_vault(self, pin: str) -> dict:
        return self._request("POST", "/api/vault/unlock", body={"pin": pin})

    def lock_vault(self) -> dict:
        return self._request("POST", "/api/vault/lock")
