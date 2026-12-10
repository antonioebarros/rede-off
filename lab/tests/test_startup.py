"""Testa o contrato do lab mesmo com provedores Compose que mascaram falhas."""

from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import Mock, call, patch

LAB = Path(__file__).resolve().parents[1]


class StartupTests(unittest.TestCase):
    def setUp(self):
        with patch.object(sys, "path", [str(LAB), *sys.path]):
            self.start = runpy.run_path(str(LAB / "lab"))["start_service"]
        self.service = {"containers": ["entrada", "app"]}
        self.compose = Mock(return_value=0)

    def test_rebuild_recreates_containers_after_successful_build(self):
        snapshot = Mock(side_effect=["a running", "b running", "c running", "d running"])
        with patch.dict(self.start.__globals__, compose_in=self.compose, container_snapshot=snapshot):
            self.assertTrue(self.start(self.service, rebuild=True))
        self.assertEqual(self.compose.call_args_list, [
            call(self.service, "build"),
            call(self.service, "up", "-d", "--no-build", "--force-recreate"),
        ])

    def test_failed_build_does_not_attempt_to_start(self):
        self.compose.return_value = 1
        with patch.dict(self.start.__globals__, compose_in=self.compose):
            self.assertFalse(self.start(self.service, rebuild=True))
        self.compose.assert_called_once_with(self.service, "build")

    def test_first_build_has_no_containers_to_recreate(self):
        snapshot = Mock(side_effect=["", "", "a running", "b running"])
        with patch.dict(self.start.__globals__, compose_in=self.compose, container_snapshot=snapshot):
            self.assertTrue(self.start(self.service, rebuild=True))
        self.assertEqual(self.compose.call_args, call(self.service, "up", "-d", "--no-build"))

    def test_missing_dependency_is_a_failure_even_if_compose_returns_zero(self):
        snapshot = Mock(side_effect=["a running", ""])
        with patch.dict(self.start.__globals__, compose_in=self.compose, container_snapshot=snapshot, warn=Mock()):
            self.assertFalse(self.start(self.service))

    def test_rebuild_rejects_previous_container_left_running(self):
        snapshot = Mock(side_effect=["a running", "b running", "a running"])
        with patch.dict(self.start.__globals__, compose_in=self.compose, container_snapshot=snapshot, warn=Mock()):
            self.assertFalse(self.start(self.service, rebuild=True))
