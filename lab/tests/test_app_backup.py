"""Restaura dados de teste em outros bancos SQLite sem tocar na biblioteca real."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from lab.app_backup import restore, snapshot, validated, verify

PIRATA_SCHEMA = """
CREATE TABLE playlists(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL);
CREATE TABLE pl_tracks(pid INTEGER,path TEXT,pos INTEGER);
CREATE TABLE tracks(id TEXT PRIMARY KEY);
"""
TUBEE_SCHEMA = """
CREATE TABLE progress(video_id TEXT PRIMARY KEY,position REAL NOT NULL,duration REAL NOT NULL,
                      updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE category_meta(cat_id TEXT PRIMARY KEY,display_title TEXT NOT NULL);
"""


class AppBackupTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))

    def database(self, filename, schema):
        conn = self.enterContext(closing(sqlite3.connect(self.root / filename)))
        conn.executescript(schema)
        return conn

    def test_pirata_restores_playlist_order_and_leaves_catalog_alone(self):
        source = self.database("pirata-source.db", PIRATA_SCHEMA)
        source.executescript("""
            INSERT INTO playlists VALUES (10,'Seleção');
            INSERT INTO pl_tracks VALUES (10,'@extra/Artista/faixa.wav',2), (10,'Artista/outra.mp3',1);
        """)
        destination = self.database("pirata-target.db", PIRATA_SCHEMA)
        destination.executescript("""
            INSERT INTO playlists VALUES (5,'Substituída');
            INSERT INTO tracks VALUES ('índice local');
        """)
        rows = validated(json.dumps(snapshot(source, "pirata")), "pirata")
        verify(destination, "pirata", rows)
        self.assertEqual(destination.execute("SELECT name FROM playlists").fetchall(), [("Substituída",)])
        restore(destination, "pirata", rows)
        self.assertEqual(snapshot(destination, "pirata"), snapshot(source, "pirata"))
        paths = destination.execute("SELECT path FROM pl_tracks ORDER BY pos").fetchall()
        self.assertEqual(paths, [("Artista/outra.mp3",), ("@extra/Artista/faixa.wav",)])
        self.assertEqual(destination.execute("SELECT id FROM tracks").fetchall(), [("índice local",)])

    def test_tubee_restores_progress_and_preserves_metadata(self):
        source = self.database("tubee-source.db", TUBEE_SCHEMA)
        source.executescript("INSERT INTO progress VALUES ('filme',12.5,50,'2026-12-10 15:00:00');")
        destination = self.database("tubee-target.db", TUBEE_SCHEMA)
        destination.executescript("INSERT INTO category_meta VALUES ('categoria','Nome local');")
        rows = validated(json.dumps(snapshot(source, "tubee")), "tubee")
        verify(destination, "tubee", rows)
        self.assertEqual(destination.execute("SELECT COUNT(*) FROM progress").fetchone()[0], 0)
        restore(destination, "tubee", rows)
        self.assertEqual(snapshot(destination, "tubee"), snapshot(source, "tubee"))
        self.assertEqual(destination.execute("SELECT display_title FROM category_meta").fetchone()[0], "Nome local")

    def test_failed_restore_rolls_back_previous_data(self):
        conn = self.database("rollback.db", PIRATA_SCHEMA)
        conn.executescript("INSERT INTO playlists VALUES (1,'Original');")
        rows = {"playlists": [[2, "A"], [2, "B"]], "pl_tracks": []}
        with self.assertRaises(sqlite3.IntegrityError):
            restore(conn, "pirata", rows)
        self.assertEqual(conn.execute("SELECT * FROM playlists").fetchall(), [(1, "Original")])

    def test_incompatible_backup_is_rejected_before_restore(self):
        backup = {"version": 1, "app": "pirata", "rows": {"playlists": [], "pl_tracks": [[7, "faixa", 1]]}}
        with self.assertRaises(ValueError):
            validated(json.dumps(backup), "tubee")
        with self.assertRaises(ValueError):
            validated(json.dumps(backup), "pirata")
        self.assertEqual(validated(json.dumps({**backup, "rows": {"playlists": [], "pl_tracks": []}}),
                                   "pirata"), {"playlists": [], "pl_tracks": []})
