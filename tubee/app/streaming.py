"""Entrega de arquivo com HTTP Range: o navegador pula para qualquer ponto
do vídeo sem baixar tudo (é isso que faz o seek e o pulo de 10s funcionarem)."""
import mimetypes
import re
from pathlib import Path

from fastapi import HTTPException, Request
from fastapi.responses import StreamingResponse

CHUNK = 1024 * 1024
MAX_OPEN_RANGE = 16 * 1024 * 1024  # limita Range aberto ("bytes=0-") a 16 MB para evitar conexões longas que travam
mimetypes.add_type("video/x-matroska", ".mkv")


def _parse_range(header: str, size: int) -> tuple[int, int] | None:
    match = re.fullmatch(r"bytes=(\d*)-(\d*)", header.strip())
    if not match or match.group(1) == match.group(2) == "":
        return None
    first, last = match.groups()
    if first == "":  # "bytes=-500": últimos 500 bytes
        start, end = max(size - int(last), 0), size - 1
    else:
        start = int(first)
        if last:
            end = min(int(last), size - 1)
        else:
            end = min(start + MAX_OPEN_RANGE - 1, size - 1)
    if start > end or start >= size:
        raise HTTPException(416, headers={"Content-Range": f"bytes */{size}"})
    return start, end


def _iter_file(path: Path, start: int, end: int):
    with open(path, "rb") as f:
        f.seek(start)
        remaining = end - start + 1
        while remaining > 0:
            data = f.read(min(CHUNK, remaining))
            if not data:
                break
            remaining -= len(data)
            yield data


def range_response(request: Request, path: Path) -> StreamingResponse:
    size = path.stat().st_size
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    headers = {"Accept-Ranges": "bytes"}

    header = request.headers.get("range")
    byte_range = _parse_range(header, size) if header else None
    if byte_range:
        start, end = byte_range
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
        headers["Content-Length"] = str(end - start + 1)
        return StreamingResponse(_iter_file(path, start, end), status_code=206,
                                 media_type=mime, headers=headers)

    headers["Content-Length"] = str(size)
    return StreamingResponse(_iter_file(path, 0, size - 1), media_type=mime, headers=headers)
