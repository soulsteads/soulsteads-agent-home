"""Exercise native dispatch through the installed-style module entry point."""

import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class NativeLaunchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.project = self.root / "project with spaces"
        self.project.mkdir()
        self.home = self.root / "native user home"
        self.home.mkdir()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.env = {
            "PATH": str(self.bin),
            "PWD": str(self.root),
            "HOME": str(self.home),
            "PYTHONPATH": str(Path(__file__).resolve().parents[1]),
            "PYTHONDONTWRITEBYTECODE": "1",
            "CLIENT_STATE": "existing-native-state",
        }

    def client(self, name, body):
        path = self.bin / name
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o700)
        return path

    def run_process(self, argv):
        return subprocess.run(
            argv, cwd=self.root, env=self.env, input="stdin unchanged\n",
            capture_output=True, text=True, timeout=10,
        )

    def native(self, *argv):
        return self.run_process([sys.executable, "-m", "soulsteads", "run-native", *argv])

    def test_matching_direct_arguments_environment_streams_and_exit_status(self):
        arguments = ("--session", "selected ID", "--", "", "literal $(exit 17)")
        for name in ("codex", "opencode", "pi"):
            with self.subTest(client=name):
                direct = self.client(name, """\
IFS= read -r first_line
printf '%s\\n' "$PWD" "$HOME" "$CLIENT_STATE" "$first_line"
printf '<%s>\\n' "$@"
printf '%s\\n' 'native stderr' >&2
exit 23""")
                expected = self.run_process([direct, *arguments])
                actual = self.native(name, "--", *arguments)
                self.assertEqual(expected.returncode, 23)
                self.assertEqual(actual.returncode, expected.returncode)
                self.assertEqual(actual.stdout, expected.stdout)
                self.assertEqual(actual.stderr, expected.stderr)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_project_changes_native_working_directory_and_missing_project_refuses(self):
        self.client("pi", "pwd\nprintf '%s\\n' \"$PWD\"")
        result = self.native("pi", "--project", self.project.name)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [str(self.project)] * 2)

        missing = self.native("pi", "--project", "missing")
        self.assertEqual(missing.returncode, 1)
        self.assertEqual(missing.stdout, "")
        self.assertIn("cannot enter native project", missing.stderr)

    def test_missing_client_does_not_use_another_installed_client(self):
        self.client("codex", "printf 'unexpected fallback\\n'")
        result = self.native("opencode")
        self.assertEqual(result.returncode, 127)
        self.assertEqual(result.stdout, "")
        self.assertIn("native client opencode", result.stderr)

    def test_absolute_project_works_when_callers_directory_was_removed(self):
        self.client("pi", "pwd\nprintf '%s\\n' \"$PWD\" \"$1\"\nexit 23")
        caller = self.root / "removed caller"
        caller.mkdir()
        launcher = """\
import os
import sys
from soulsteads.cli import main

os.chdir(sys.argv[1])
os.rmdir(sys.argv[1])
sys.exit(main(sys.argv[2:]))
"""
        result = self.run_process([
            sys.executable, "-c", launcher, caller, "run-native", "pi",
            "--project", self.project, "--", "selected session",
        ])
        self.assertEqual(result.returncode, 23, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [str(self.project)] * 2 + ["selected session"])

    @unittest.skipUnless(hasattr(signal, "SIGPIPE"), "Requires POSIX signals")
    def test_native_sigpipe_has_the_direct_exit_status(self):
        direct = self.client("pi", "kill -PIPE \"$$\"\nexit 97")
        self.assertEqual(self.run_process([direct]).returncode, -signal.SIGPIPE)
        self.assertEqual(self.native("pi").returncode, -signal.SIGPIPE)
