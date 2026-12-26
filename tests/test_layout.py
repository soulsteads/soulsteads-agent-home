"""Fresh Agent Home directory defaults, without importing personal agent data."""
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from soulsteads.cli import parser
from soulsteads.core import create, HomeError
from soulsteads.hermes_import import _import_target
from soulsteads.paths import agents_dir

ROOT = Path(__file__).resolve().parents[1]


class LayoutTests(unittest.TestCase):
    def test_defaults_are_consistent_and_explicit_overrides_preserved(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary).resolve()
            with patch.dict(os.environ, {"HOME": str(home)}, clear=False):
                os.environ.pop("SOULSTEADS_HOME", None)
                expected = home / ".soulsteads/home/agents"
                self.assertEqual(agents_dir(), expected)
                self.assertEqual(parser().parse_args(["create", "ada", "--runtime", "pi"]).agents_dir, expected)
                self.assertEqual(parser().parse_args(["settings", "inspect", "--runtime", "pi"]).home, expected / "default")
                self.assertEqual(parser().parse_args(["settings", "apply", "--plan-file", "unused.json"]).home, expected / "default")
                self.assertEqual(parser().parse_args(["--agents-dir", str(home / "explicit"), "create", "ada", "--runtime", "pi"]).agents_dir, home / "explicit")
                os.environ["SOULSTEADS_HOME"] = str(home / "explicit-settings")
                self.assertEqual(parser().parse_args(["settings", "inspect", "--runtime", "pi"]).home, home / "explicit-settings")
                self.assertEqual(parser().parse_args(["settings", "inspect", "--runtime", "pi", "--home", str(home / "different")]).home, home / "different")
                target, _ = _import_target("imported", None, None, home / "source", home / "source/profile", None)
                self.assertEqual(target, expected / "imported")
                target, _ = _import_target("imported", None, home / "explicit", home / "source", home / "source/profile", None)
                self.assertEqual(target, home / "explicit/imported")

    def test_real_cli_creates_private_new_profile_without_scanning_old_root(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary).resolve()
            legacy = home / ".soulsteads/agents/ada"
            legacy.mkdir(parents=True)
            marker = legacy / "SOUL.md"
            marker.write_text("synthetic marker\n")
            env = dict(os.environ, HOME=str(home))
            invoke = lambda *args: subprocess.run(
                [sys.executable, "-m", "soulsteads", *args], env=env, cwd=ROOT,
                capture_output=True, text=True, timeout=15,
            )
            result = invoke("create", "ada", "--runtime", "opencode")
            self.assertEqual(result.returncode, 0, result.stderr)
            target = home / ".soulsteads/home/agents/ada"
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE((target / "SOUL.md").stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(target.parent.parent.stat().st_mode), 0o700)
            self.assertEqual(marker.read_text(), "synthetic marker\n")
            verified = invoke("verify", "ada")
            self.assertEqual(verified.returncode, 0, verified.stderr)
            self.assertIn(json.loads(verified.stdout)["status"], ("passed", "needs-review"))
            self.assertNotEqual(invoke("create", "ada", "--runtime", "opencode").returncode, 0)
            self.assertEqual(marker.read_text(), "synthetic marker\n")
            self.assertEqual(invoke("create", "custom", "--runtime", "pi", "--path", str(home / "custom")).returncode, 0)
            self.assertTrue((home / "custom/SOUL.md").is_file())

    def test_direct_create_uses_default_and_refuses_symlink_destination(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary).resolve()
            real = home / "outside"
            real.mkdir()
            with patch.dict(os.environ, {"HOME": str(home)}, clear=False):
                (home / ".soulsteads").symlink_to(real)
                with self.assertRaises(HomeError):
                    create("ada", "pi")
                self.assertFalse(list(real.iterdir()))
                (home / ".soulsteads").unlink()
                target = create("ada", "pi")
                self.assertEqual(target, agents_dir() / "ada")
                self.assertEqual(stat.S_IMODE((home / ".soulsteads").stat().st_mode), 0o700)
