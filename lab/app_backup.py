"""Exporta e restaura somente os dados de usuário selecionados de cada app."""

import argparse
from contextlib import closing
import json
from math import isfinite
from pathlib import Path
import sqlite3
import sys

DATABASES = {
    "pirata": ("radiox", "radiox.db"),
    "tubee": ("tubee", "tubee.db"),
}
TABLES = {
    "pirata": {
        "playlists": ("id,name", (int, str)),
        "pl_tracks": ("pid,path,pos", (int, str, int)),
    },
    "tubee": {
        "progress": ("video_id,position,duration,updated_at", (str, (int, float), (int, float), str)),
    },
}


def snapshot(conn, app):
    with conn:
        conn.execute("BEGIN")
        rows = {
            name: conn.execute(f"SELECT {columns} FROM {name}").fetchall()
            for name, (columns, _) in TABLES[app].items()
        }
    return {"version": 1, "app": app, "rows": rows}


def validated(raw, app):
    backup = json.loads(raw)
    if not isinstance(backup, dict) or type(backup.get("version")) is not int or backup["version"] != 1:
        raise ValueError("Formato do backup de dados inválido.")
    if backup.get("app") != app:
        raise ValueError("O arquivo pertence a outro aplicativo.")
    rows = backup.get("rows")
    if not isinstance(rows, dict) or rows.keys() != TABLES[app].keys():
        raise ValueError("Tabelas do backup inválidas.")
    for name, (_, types) in TABLES[app].items():
        if not isinstance(rows[name], list):
            raise ValueError(f"Dados inválidos na tabela {name}.")
        for row in rows[name]:
            if not isinstance(row, list) or len(row) != len(types) or any(
                type(value) not in (allowed if isinstance(allowed, tuple) else (allowed,))
                or (type(value) is float and not isfinite(value))
                or (type(value) is int and not -(2**63) <= value < 2**63)
                for value, allowed in zip(row, types)
            ):
                raise ValueError(f"Dados inválidos na tabela {name}.")
    if app == "pirata":
        ids = {row[0] for row in rows["playlists"]}
        if any(pid not in ids for pid, _, _ in rows["pl_tracks"]):
            raise ValueError("O backup tem faixas vinculadas a playlists inexistentes.")
    return rows


def restore(conn, app, rows):
    tables = TABLES[app]
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        for name in reversed(tables):
            conn.execute(f"DELETE FROM {name}")
        for name, (columns, types) in tables.items():
            params = ",".join("?" for _ in types)
            conn.executemany(f"INSERT INTO {name} ({columns}) VALUES ({params})", rows[name])


def verify(conn, app, rows):
    with closing(sqlite3.connect(":memory:")) as scratch:
        for name in TABLES[app]:
            schema = conn.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (name,),
            ).fetchone()
            if not schema:
                raise ValueError("O banco do serviço ainda não foi inicializado.")
            scratch.execute(schema[0])
        restore(scratch, app, rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("export", "verify", "restore"))
    parser.add_argument("app", choices=DATABASES)
    args = parser.parse_args()
    database = Path("/data") / DATABASES[args.app][1]
    mode = "rw" if args.action == "restore" else "ro"
    try:
        with closing(sqlite3.connect(f"{database.as_uri()}?mode={mode}", uri=True, timeout=10)) as conn:
            if args.action == "export":
                print(json.dumps(snapshot(conn, args.app), allow_nan=False))
            elif args.action == "verify":
                verify(conn, args.app, validated(sys.stdin.buffer.read(), args.app))
            else:
                restore(conn, args.app, validated(sys.stdin.buffer.read(), args.app))
    except (ValueError, OSError, sqlite3.Error):
        parser.exit(1, "Não foi possível processar os dados do app. Confira se o serviço está pronto e se o arquivo é compatível.\n")


if __name__ == "__main__":
    main()
