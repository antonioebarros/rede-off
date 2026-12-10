"""Regressões nas fronteiras de privacidade usadas pelo lab."""

import base64
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from lab.gui import launcher
from lab.vpn_backup import validate
from legal.app import vault as book_vault
from pirata.app import pin
from tubee.app import config, media, scanner, vault


class VaultTests(unittest.TestCase):
    def test_pirata_accepts_old_pin_then_stores_only_hash(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "pin.txt").write_text("123456\n")
            self.assertTrue(pin.verify(path, "123456"))
            self.assertFalse((path / "pin.txt").exists())
            self.assertNotIn("123456", (path / "pin.hash").read_text().split(":"))
            self.assertTrue(pin.verify(path, "123456"))
            self.assertFalse(pin.verify(path, "wrong"))

    def test_tubee_revokes_file_links_with_their_session(self):
        first = vault.make_token()
        second = vault.make_token()
        link = vault.make_file_token("video", first)
        try:
            self.assertTrue(vault.verify_file_token(link, "video"))
            self.assertFalse(vault.verify_file_token(link, "other"))
            vault.revoke(first)
            self.assertFalse(vault.verify_token(first))
            self.assertFalse(vault.verify_file_token(link, "video"))
            self.assertTrue(vault.verify_token(second))
        finally:
            vault.revoke(first)
            vault.revoke(second)

    def test_legal_can_revoke_a_session(self):
        with TemporaryDirectory() as directory, patch.object(book_vault, "FILE", Path(directory) / "vault.json"):
            book_vault.set_pin("123456")
            token = book_vault.make_token()
            self.assertTrue(book_vault.valid_token(token))
            book_vault.revoke(token)
            self.assertFalse(book_vault.valid_token(token))

    def test_tubee_accepts_old_pin_then_stores_only_hash(self):
        with TemporaryDirectory() as directory, patch.object(config, "PIN", ""), \
                patch.object(config, "DATA_DIR", Path(directory)):
            legacy = Path(directory) / "pin.txt"
            legacy.write_text("abcdef\n")
            self.assertEqual(vault.attempt("abcdef"), "ok")
            self.assertFalse(legacy.exists())
            self.assertEqual(vault.attempt("abcdef"), "ok")

    def test_tubee_private_thumbnail_is_reused_in_memory_without_writing_cache(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "private.mp4"
            source.write_bytes(b"first version")
            video = scanner.Video("private", "private", source, "root", private=True)
            disk_cache = root / "cache"
            media._private_thumbnail.cache_clear()
            try:
                with patch.object(config, "CACHE_DIR", disk_cache), patch.object(
                    media, "_thumbnail_jpeg", side_effect=[b"first jpeg", b"second jpeg"],
                ) as render:
                    self.assertIsNone(media.thumbnail(video))
                    self.assertEqual(media.private_thumbnail(video), b"first jpeg")
                    self.assertEqual(media.private_thumbnail(video), b"first jpeg")
                    source.write_bytes(b"a replacement with a different size")
                    self.assertEqual(media.private_thumbnail(video), b"second jpeg")
                    self.assertEqual(render.call_count, 2)
                    self.assertFalse(disk_cache.exists())
            finally:
                media._private_thumbnail.cache_clear()

    def test_tubee_does_not_index_symlinks_or_extra_in_public_library(self):
        with TemporaryDirectory() as directory:
            root = Path(directory) / "main"
            root.mkdir()
            private = root / "private"
            private.mkdir()
            (private / config.HIDDEN_MARKER).touch()
            (private / "original.mp4").touch()
            (root / "alias").symlink_to(private, target_is_directory=True)
            extra = Path(directory) / "extra"
            extra.mkdir()
            (extra / "extra.mkv").touch()
            public = scanner.Library(root)
            full = scanner.Library(root, include_hidden=True, extra_root=extra)
            public.refresh(force=True)
            full.refresh(force=True)
            self.assertFalse(public.videos)
            self.assertEqual({video.title for video in full.videos.values()}, {"original", "extra"})
            self.assertTrue(all(video.private for video in full.videos.values()))


class LauncherTests(unittest.TestCase):
    def test_requires_known_volume_even_at_same_path(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            config_file = root / "config.json"
            (root / "lab").touch()
            (root / "gui" / "internet_off").mkdir(parents=True)
            with patch.object(launcher, "CONFIG", config_file):
                launcher.salvar_pasta_lab(root, config_file)
                self.assertEqual(launcher.resolver_lab(), root)
                with patch.object(launcher, "identidade_volume", return_value=-1):
                    self.assertIsNone(launcher.resolver_lab())


class BackupTests(unittest.TestCase):
    def setUp(self):
        key = base64.b64encode(bytes(range(32))).decode()
        self.state = {
            "endpoint": "192.0.2.10", "port": 51821,
            "server_private": key, "server_public": key,
            "peers": {"phone": {"ip": "10.8.0.2", "private": key, "public": key, "psk": key}},
        }

    def test_accepts_valid_backup(self):
        validate(self.state, "10.8.0")

    def test_rejects_invalid_peer_ip(self):
        self.state["peers"]["phone"]["ip"] = "10.8.0.1"
        with self.assertRaises(ValueError):
            validate(self.state, "10.8.0")

    def test_rejects_invalid_peer_name(self):
        self.state["peers"]["phone device"] = self.state["peers"].pop("phone")
        with self.assertRaises(ValueError):
            validate(self.state, "10.8.0")
