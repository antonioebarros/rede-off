"""SQLite para o que o disco não guarda: progresso, metadados de obras e cache de MediaInfo."""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing

from . import config


def _conn() -> sqlite3.Connection:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init() -> None:
    with closing(_conn()) as conn, conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS progress (
                   video_id   TEXT PRIMARY KEY,
                   position   REAL NOT NULL,
                   duration   REAL NOT NULL,
                   updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
               )"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS category_meta (
                   cat_id        TEXT PRIMARY KEY,
                   display_title TEXT NOT NULL DEFAULT '',
                   media_type    TEXT NOT NULL DEFAULT '',
                   year          TEXT NOT NULL DEFAULT '',
                   genres        TEXT NOT NULL DEFAULT '',
                   creator       TEXT NOT NULL DEFAULT '',
                   synopsis      TEXT NOT NULL DEFAULT '',
                   rating        REAL,
                   status        TEXT NOT NULL DEFAULT '',
                   updated_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
               )"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS video_mediainfo (
                   video_id       TEXT PRIMARY KEY,
                   mtime          REAL NOT NULL,
                   duration       REAL NOT NULL DEFAULT 0,
                   width          INTEGER NOT NULL DEFAULT 0,
                   height         INTEGER NOT NULL DEFAULT 0,
                   resolution_tag TEXT NOT NULL DEFAULT '',
                   info_json      TEXT NOT NULL
               )"""
        )


# --- Progresso de reprodução -----------------------------------------------

def get_progress(video_id: str) -> dict | None:
    with closing(_conn()) as conn:
        row = conn.execute(
            "SELECT position, duration FROM progress WHERE video_id = ?", (video_id,)
        ).fetchone()
    return dict(row) if row else None


def save_progress(video_id: str, position: float, duration: float) -> None:
    with closing(_conn()) as conn, conn:
        conn.execute(
            """INSERT INTO progress (video_id, position, duration) VALUES (?, ?, ?)
               ON CONFLICT(video_id) DO UPDATE SET
                   position = excluded.position,
                   duration = excluded.duration,
                   updated_at = CURRENT_TIMESTAMP""",
            (video_id, position, duration),
        )


def mark_watched(video_id: str, duration: float = 0.0) -> None:
    with closing(_conn()) as conn, conn:
        if duration <= 0:
            row = conn.execute(
                "SELECT duration FROM video_mediainfo WHERE video_id = ?", (video_id,)
            ).fetchone()
            if row and row["duration"] and row["duration"] > 0:
                duration = float(row["duration"])
        if duration <= 0:
            row = conn.execute(
                "SELECT duration FROM progress WHERE video_id = ?", (video_id,)
            ).fetchone()
            if row and row["duration"] and row["duration"] > 0:
                duration = float(row["duration"])
        if duration <= 0:
            duration = 1.0
        conn.execute(
            """INSERT INTO progress (video_id, position, duration) VALUES (?, ?, ?)
               ON CONFLICT(video_id) DO UPDATE SET
                   position = excluded.position,
                   duration = excluded.duration,
                   updated_at = CURRENT_TIMESTAMP""",
            (video_id, duration, duration),
        )


def clear_progress(video_id: str) -> None:
    with closing(_conn()) as conn, conn:
        conn.execute("DELETE FROM progress WHERE video_id = ?", (video_id,))


def all_progress() -> dict[str, float]:
    """video_id -> fração assistida (0 a 1), para as barrinhas nas listas."""
    with closing(_conn()) as conn:
        rows = conn.execute("SELECT video_id, position, duration FROM progress").fetchall()
    return {r["video_id"]: min(r["position"] / r["duration"], 1.0) for r in rows if r["duration"] > 0}


def recent(limit: int = 24) -> list[dict]:
    """Vídeos começados e não terminados, do mais recente para o mais antigo."""
    with closing(_conn()) as conn:
        rows = conn.execute(
            """SELECT video_id, position, duration FROM progress
               WHERE position >= 10 AND duration > 0
                 AND position < duration - 10
                 AND position / duration < 0.95
               ORDER BY updated_at DESC
               LIMIT ?""",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


# --- Metadados editáveis de obras / cursos ---------------------------------

def _row_to_meta(row: sqlite3.Row) -> dict:
    return {
        "display_title": row["display_title"] or "",
        "media_type": row["media_type"] or "",
        "year": row["year"] or "",
        "genres": row["genres"] or "",
        "creator": row["creator"] or "",
        "synopsis": row["synopsis"] or "",
        "rating": row["rating"],
        "status": row["status"] or "",
    }


def get_category_meta(cat_id: str) -> dict | None:
    with closing(_conn()) as conn:
        row = conn.execute(
            """SELECT display_title, media_type, year, genres, creator, synopsis, rating, status
               FROM category_meta WHERE cat_id = ?""",
            (cat_id,),
        ).fetchone()
    return _row_to_meta(row) if row else None


def all_category_meta() -> dict[str, dict]:
    with closing(_conn()) as conn:
        rows = conn.execute(
            """SELECT cat_id, display_title, media_type, year, genres, creator, synopsis, rating, status
               FROM category_meta"""
        ).fetchall()
    return {r["cat_id"]: _row_to_meta(r) for r in rows}


def save_category_meta(cat_id: str, data: dict) -> dict:
    display_title = str(data.get("display_title") or "").strip()[:200]
    media_type = str(data.get("media_type") or "").strip().lower()[:30]
    year = str(data.get("year") or "").strip()[:20]
    genres = str(data.get("genres") or "").strip()[:300]
    creator = str(data.get("creator") or "").strip()[:160]
    synopsis = str(data.get("synopsis") or "").strip()[:4000]
    status = str(data.get("status") or "").strip().lower()[:30]
    rating_raw = data.get("rating")
    rating: float | None = None
    if rating_raw is not None and str(rating_raw).strip() != "":
        try:
            r = float(rating_raw)
            if 0.0 <= r <= 10.0:
                rating = round(r, 1)
        except (TypeError, ValueError):
            rating = None

    with closing(_conn()) as conn, conn:
        conn.execute(
            """INSERT INTO category_meta
                   (cat_id, display_title, media_type, year, genres, creator, synopsis, rating, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(cat_id) DO UPDATE SET
                   display_title = excluded.display_title,
                   media_type    = excluded.media_type,
                   year          = excluded.year,
                   genres        = excluded.genres,
                   creator       = excluded.creator,
                   synopsis      = excluded.synopsis,
                   rating        = excluded.rating,
                   status        = excluded.status,
                   updated_at    = CURRENT_TIMESTAMP""",
            (cat_id, display_title, media_type, year, genres, creator, synopsis, rating, status),
        )
    return {
        "display_title": display_title,
        "media_type": media_type,
        "year": year,
        "genres": genres,
        "creator": creator,
        "synopsis": synopsis,
        "rating": rating,
        "status": status,
    }


# --- Cache de MediaInfo (ffprobe) ------------------------------------------

def get_mediainfo(video_id: str, mtime: float) -> dict | None:
    with closing(_conn()) as conn:
        row = conn.execute(
            "SELECT mtime, info_json FROM video_mediainfo WHERE video_id = ?",
            (video_id,),
        ).fetchone()
    if not row or abs(float(row["mtime"]) - float(mtime)) > 1.0:
        return None
    try:
        return json.loads(row["info_json"])
    except json.JSONDecodeError:
        return None


def save_mediainfo(
    video_id: str,
    mtime: float,
    duration: float,
    width: int,
    height: int,
    resolution_tag: str,
    info: dict,
) -> None:
    with closing(_conn()) as conn, conn:
        conn.execute(
            """INSERT INTO video_mediainfo
                   (video_id, mtime, duration, width, height, resolution_tag, info_json)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(video_id) DO UPDATE SET
                   mtime          = excluded.mtime,
                   duration       = excluded.duration,
                   width          = excluded.width,
                   height         = excluded.height,
                   resolution_tag = excluded.resolution_tag,
                   info_json      = excluded.info_json""",
            (
                video_id,
                mtime,
                float(duration or 0.0),
                int(width or 0),
                int(height or 0),
                str(resolution_tag or ""),
                json.dumps(info, ensure_ascii=False),
            ),
        )


def all_mediainfo_brief() -> dict[str, dict]:
    with closing(_conn()) as conn:
        rows = conn.execute(
            "SELECT video_id, duration, resolution_tag FROM video_mediainfo"
        ).fetchall()
    return {
        r["video_id"]: {
            "duration": float(r["duration"] or 0.0),
            "resolution_tag": r["resolution_tag"] or "",
        }
        for r in rows
    }
