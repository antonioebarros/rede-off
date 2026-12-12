"""Contratos do canal privado de configuração de cofres."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

LAB = Path(__file__).resolve().parents[1]

with patch.object(sys, "path", [str(LAB), *sys.path]):
    import vault_admin


class VaultAdminTests(unittest.TestCase):
    def test_credential_is_passed_only_by_stdin(self):
        credential = "Ritmo & corda 21"
        with patch.object(vault_admin, "_rodar", return_value=subprocess.CompletedProcess([], 0)) as run:
            vault_admin.definir("podman", "pirata", credential)
        (command, data), _ = run.call_args
        self.assertNotIn(credential, " ".join(command))
        self.assertEqual(data, credential.encode())
        self.assertEqual(command[:4], ["podman", "exec", "-i", "radiox"])

    def test_tubee_restart_only_follows_a_successful_write(self):
        with patch.object(vault_admin, "_rodar", side_effect=[
            subprocess.CompletedProcess([], 0), subprocess.CompletedProcess([], 1),
        ]) as run:
            with self.assertRaisesRegex(vault_admin.ErroCofre, "^Senha salva. Reinicie"):
                vault_admin.definir("podman", "tubee", "teste-123")
        self.assertEqual(run.call_args.args[0], ["podman", "restart", "tubee"])

        with patch.object(vault_admin, "_rodar", return_value=subprocess.CompletedProcess([], 1)) as run:
            with self.assertRaises(vault_admin.ErroCofre):
                vault_admin.definir("podman", "tubee", "teste-123")
        run.assert_called_once()

    def test_format_validation_happens_before_accessing_container(self):
        with patch.object(vault_admin, "_rodar") as run:
            for service, invalid in (("legal", "123A"), ("tubee", "12345"), ("pirata", "test123\n")):
                with self.subTest(service=service), self.assertRaises(vault_admin.ErroCofre):
                    vault_admin.definir("podman", service, invalid)
        run.assert_not_called()

    def test_tubee_worker_uses_the_existing_hash_and_respects_environment_pin(self):
        with tempfile.TemporaryDirectory() as data:
            root = LAB.parent / "tubee"
            env = {**os.environ, "TUBEE_DATA_DIR": data, "TUBEE_PIN": ""}
            command = [sys.executable, "-B", "-c", vault_admin._WORKER, "tubee"]

            def worker(action, credential=b"", **override):
                return subprocess.run(
                    [*command, action], input=credential, cwd=root,
                    env={**env, **override}, capture_output=True, check=False,
                )

            self.assertEqual(worker("status").stdout.strip(), b"indefinido")
            self.assertEqual(worker("definir", b"test-only-123").returncode, 0)
            path = Path(data) / "pin.hash"
            written = path.read_bytes()
            self.assertNotIn(b"test-only-123", written)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(worker("status").stdout.strip(), b"definido")
            self.assertEqual(worker("definir", b"test-only-456", TUBEE_PIN="fixed-test").returncode, 3)
            self.assertEqual(path.read_bytes(), written)
            self.assertEqual(worker("definir", b"test-only-456").returncode, 0)
            self.assertNotEqual(path.read_bytes(), written)
