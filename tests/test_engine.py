#!/usr/bin/env python3
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "linux"))

import engine  # noqa: E402


class HostsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.hosts = Path(self.tmp.name) / "hosts"
        self.hosts.write_text(
            "127.0.0.1 localhost\n0.0.0.0 custom.microsoft.com\n",
            encoding="utf-8",
        )
        os.environ["SUPERTWEAKER_HOSTS"] = str(self.hosts)
        os.environ["SUPERTWEAKER_HOME"] = str(Path(self.tmp.name) / "data")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_marker_block_preserves_user_microsoft_line(self) -> None:
        engine.hosts_apply()
        text = self.hosts.read_text(encoding="utf-8")
        self.assertIn("custom.microsoft.com", text)
        self.assertIn(engine.HOSTS_START, text)
        engine.hosts_undo()
        text = self.hosts.read_text(encoding="utf-8")
        self.assertIn("custom.microsoft.com", text)
        self.assertNotIn(engine.HOSTS_START, text)

    def test_damaged_markers_raise(self) -> None:
        self.hosts.write_text(engine.HOSTS_START + "\n0.0.0.0 x\n", encoding="utf-8")
        with self.assertRaises(engine.EngineError):
            engine.hosts_apply()

    def test_hosts_write_keeps_world_readable_mode(self) -> None:
        self.hosts.chmod(0o644)
        engine.hosts_apply()
        self.assertEqual(self.hosts.stat().st_mode & 0o777, 0o644)
        engine.hosts_undo()
        self.assertEqual(self.hosts.stat().st_mode & 0o777, 0o644)

    def test_damaged_markers_return_error_from_apply(self) -> None:
        self.hosts.write_text(engine.HOSTS_START + "\n0.0.0.0 x\n", encoding="utf-8")
        catalog = engine.by_id("linux")
        hosts_id = next(tid for tid, item in catalog.items() if item.get("apply") == "supertweaker-hosts-apply")
        result = engine.apply_tweak(hosts_id, "apply")
        self.assertNotEqual(result["exitCode"], 0)


class CatalogSmoke(unittest.TestCase):
    def test_linux_helper_rejects_unknown_id(self) -> None:
        result = engine.apply_tweak("not_a_real_tweak", "status")
        self.assertEqual(result["exitCode"], 2)


class BaselineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["SUPERTWEAKER_HOME"] = str(Path(self.tmp.name) / "data")
        engine.DATA_DIR = Path(os.environ["SUPERTWEAKER_HOME"])

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_baseline_keeps_later_tweaks(self) -> None:
        first = engine.capture_baseline(["linux_modprobe_blacklist_pcspkr"])
        second = engine.capture_baseline(["linux_io_scheduler_none_all_nvme"])
        self.assertIn("linux_modprobe_blacklist_pcspkr", first["tweaks"])
        self.assertIn("linux_modprobe_blacklist_pcspkr", second["tweaks"])
        self.assertIn("linux_io_scheduler_none_all_nvme", second["tweaks"])

    def test_dry_run_does_not_write_baseline(self) -> None:
        baseline = Path(os.environ["SUPERTWEAKER_HOME"]) / "baseline.json"
        result = engine.apply_tweak("linux_gnome_cursor_size_24", "apply", dry_run=True)
        self.assertEqual(result["exitCode"], 0)
        self.assertFalse(baseline.exists())

    def test_privileged_catalog_ignores_env_override(self) -> None:
        from unittest import mock
        with mock.patch.object(engine, "privileged", return_value=True):
            found = engine.find_catalog_dir()
        self.assertEqual(found, engine.ROOT / "catalog")

    def test_nvme_restore_uses_baseline_scheduler(self) -> None:
        self.assertEqual(engine.parse_nvme_scheduler("none [mq-deadline] kyber bfq"), "mq-deadline")
        catalog = engine.by_id("linux")
        tweak = catalog["linux_io_scheduler_none_all_nvme"]
        command = engine.resolve_command(
            tweak,
            "restore",
            {"tweaks": {"linux_io_scheduler_none_all_nvme": {"check": "none [mq-deadline] kyber\n"}}},
        )
        self.assertIn("echo mq-deadline", command)
        self.assertNotEqual(command, "true")


if __name__ == "__main__":
    unittest.main()
