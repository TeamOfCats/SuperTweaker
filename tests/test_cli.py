#!/usr/bin/env python3
from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def core_bin() -> Path:
    for candidate in (
        ROOT / "core" / "target" / "release" / "supertweaker",
        ROOT / "core" / "target" / "debug" / "supertweaker",
    ):
        if candidate.is_file():
            return candidate
    raise unittest.SkipTest("build the shared core first: cargo build --manifest-path core/Cargo.toml")


class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["SUPERTWEAKER_HOME"] = str(Path(self.tmp.name) / "data")
        os.environ["SUPERTWEAKER_CATALOG"] = str(ROOT / "catalog")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env["SUPERTWEAKER_HOME"] = os.environ["SUPERTWEAKER_HOME"]
        env["SUPERTWEAKER_CATALOG"] = os.environ["SUPERTWEAKER_CATALOG"]
        return subprocess.run(
            [str(core_bin()), "--os", "linux", *args],
            text=True,
            capture_output=True,
            env=env,
            cwd=str(ROOT),
        )

    def test_version(self) -> None:
        proc = self.run_cli("version")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("5.0.0", proc.stdout)

    def test_list_and_show(self) -> None:
        proc = self.run_cli("--lang", "en", "list", "--query", "inotify")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("linux_sysctl_inotify", proc.stdout)
        show = self.run_cli("show", "linux_modprobe_blacklist_pcspkr")
        self.assertEqual(show.returncode, 0, show.stderr)
        self.assertIn("pcspkr", show.stdout)

    def test_preset_list_and_dry_run(self) -> None:
        proc = self.run_cli("preset", "list")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("gaming", proc.stdout)
        dry = self.run_cli("--fake", "apply", "--dry-run", "linux_gnome_dark_mode")
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertFalse((Path(os.environ["SUPERTWEAKER_HOME"]) / "baseline.json").exists())

    def test_export_script(self) -> None:
        dest = Path(self.tmp.name) / "out.sh"
        proc = self.run_cli("export", "--preset", "dev", "--out", str(dest), "--shell", "bash")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        text = dest.read_text(encoding="utf-8")
        self.assertIn("#!/usr/bin/env bash", text)
        self.assertIn("apply|revert", text)
        self.assertNotIn("\r", text)
        self.assertTrue(dest.stat().st_mode & 0o111)

    def test_run_sh_helper_and_cli_flags(self) -> None:
        run_sh = ROOT / "apps" / "linux" / "run.sh"
        env = os.environ.copy()
        env["SUPERTWEAKER_CATALOG"] = str(ROOT / "catalog")
        version = subprocess.run(
            [str(run_sh), "--cli", "version"],
            text=True,
            capture_output=True,
            env=env,
            cwd=str(ROOT),
        )
        self.assertEqual(version.returncode, 0, version.stderr)
        self.assertIn("5.0.0", version.stdout)
        helper = subprocess.run(
            [str(run_sh), "--helper", "apply", "linux_gnome_dark_mode"],
            text=True,
            capture_output=True,
            env=env,
            cwd=str(ROOT),
        )
        self.assertNotIn("unknown command", helper.stderr)
        self.assertNotIn("unknown command", helper.stdout)

    def test_python_client_parses_core_json(self) -> None:
        sys_path = str(ROOT / "apps" / "linux")
        if sys_path not in __import__("sys").path:
            __import__("sys").path.insert(0, sys_path)
        os.environ["SUPERTWEAKER_BACKEND"] = "fake"
        from core_client import status_many

        found = status_many(["linux_gnome_dark_mode"])
        self.assertIn("linux_gnome_dark_mode", found)

    def test_preset_rejects_unknown_verb(self) -> None:
        proc = self.run_cli("preset", "foo", "gaming")
        self.assertEqual(proc.returncode, 2)


if __name__ == "__main__":
    unittest.main()
