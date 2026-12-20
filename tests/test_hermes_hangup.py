"""A real controlling terminal hangup must unwind the installed launch path."""

import os
import pty
import re
import select
import signal
import subprocess
import sys
import tempfile
import termios
import time
import unittest
from pathlib import Path


@unittest.skipUnless(sys.platform.startswith("linux"), "requires Linux controlling terminal")
class HermesHangupTests(unittest.TestCase):
    def test_hangup_cleans_launch_and_discards_incomplete_input(self):
        for phase in ("input", "setting-echo", "writing-prompt", "active", "signal", "signal-setting-echo"):
            with self.subTest(phase=phase), tempfile.TemporaryDirectory() as location:
                root = Path(location)
                for directory in ("source", "project", "account"):
                    (root / directory).mkdir(mode=0o700)
                (root / "source/SOUL.md").write_text("Synthetic identity\n")
                auth = root / "account/auth.json"
                auth.touch(mode=0o600)
                auth.write_text("synthetic")
                client = root / "codex"
                client.write_text(
                    "#!/bin/sh\n"
                    'if [ "$1" = --version ]; then echo "codex-cli 0.179.0"; exit; fi\n'
                    'cat > received\n'
                    'printf "%s\\n%s\\n" "$$" "$HOME" > ready\n'
                    'exec /usr/bin/sleep 30\n'
                )
                client.chmod(0o700)
                args = [
                    sys.executable, "-c", _CHILD, str(root), phase, "run-hermes", "fixture", "--session",
                    "--source", str(root / "source"), "--workspace", str(root / "project"),
                    "--codex-home", str(root / "account"), "--model", "offline",
                ]
                self._exercise(root, args, phase)

    def _exercise(self, root, args, phase):
        master, slave = pty.openpty()
        # A separately redirected error stream must remain usable on hangup.
        diagnostic = root / "diagnostic"
        with diagnostic.open("wb") as errors:
            process = subprocess.Popen(args, stdin=slave, stdout=slave, stderr=errors)
        os.close(slave)
        ready = root / "project/ready"

        def read_until(needle):
            data = bytearray()
            until = time.monotonic() + 4
            while time.monotonic() < until:
                if select.select([master], [], [], 0.1)[0]:
                    data.extend(os.read(master, 8192))
                    if needle in data:
                        return data
            self.fail(f"session never reached {needle!r}: {data!r}")

        try:
            read_until(b"hermes> ")
            os.write(master, b"inspect\n")
            report = read_until(b"hermes> ")
            token = re.search(rb'"review_id": "([a-f0-9]{64})"', report)[1]
            os.write(master, b"link " + token + b"\n")
            self.assertIn(b"Linked.", read_until(b"hermes> "))
            os.write(master, b"run\n")
            setting_echo = phase in ("setting-echo", "signal-setting-echo")
            read_until(b"Echo is disabled." if setting_echo else b"Ctrl-C cancels.")
            self.assertFalse(termios.tcgetattr(master)[3] & termios.ECHO)
            os.write(master, b"PRIVATE_TASK\n")
            if phase == "active":
                os.write(master, b".\n")
                self.assertNotIn(b"PRIVATE_TASK", read_until(b"Starting a fresh native Codex session."))
                until = time.monotonic() + 4
                while not (ready.exists() and ready.stat().st_size):
                    self.assertLess(time.monotonic(), until)
                    time.sleep(0.01)
                native_pid, projection = ready.read_text().splitlines()
                self.assertTrue(Path(projection).exists())
                self.assertTrue((root / "account/config.toml").exists())
            if phase in ("signal", "signal-setting-echo"):
                process.send_signal(signal.SIGHUP)
                self.assertIn(b"Live terminal still usable.", read_until(b"Live terminal still usable."))
                self.assertTrue(termios.tcgetattr(master)[3] & termios.ECHO)
            else:
                os.close(master)
                master = None
            self.assertEqual(process.wait(timeout=8), 129)
            self.assertEqual(diagnostic.read_text(), "Diagnostics still usable.\n")
            self.assertFalse((root / "account/config.toml").exists())
            if phase == "active":
                self.assertFalse(Path(f"/proc/{native_pid}").exists())
                self.assertFalse(Path(projection).exists())
            else:
                self.assertFalse(ready.exists())
        finally:
            if master is not None:
                os.close(master)
            if process.poll() is None:
                process.kill()
                process.wait()


_CHILD = """
import fcntl, io, os, sys, termios, time
from pathlib import Path
from soulsteads import cli, hermes_launch
os.setsid()
fcntl.ioctl(0, termios.TIOCSCTTY, 0)
location = Path(sys.argv[1])
phase = sys.argv[2]
if phase == "writing-prompt":
    class PromptOutput(io.FileIO):
        def write(self, data):
            written = super().write(data)
            # Pause after the kernel accepted the prompt but before the
            # buffered writer can record that the call completed.
            if b"Ctrl-C cancels." in bytes(data):
                time.sleep(20)
            return written

    sys.stdout = io.TextIOWrapper(
        io.BufferedWriter(PromptOutput(1, "wb", closefd=False)),
        encoding="utf-8", line_buffering=True,
    )
if phase in ("setting-echo", "signal-setting-echo"):
    native_tcsetattr = termios.tcsetattr

    def pause_after_disabling_echo(fd, when, attrs):
        native_tcsetattr(fd, when, attrs)
        if not attrs[3] & termios.ECHO:
            # Let the parent interrupt the real terminal transition before
            # the kernel call returns to the task input code.
            print("Echo is disabled.", flush=True)
            time.sleep(20)

    termios.tcsetattr = pause_after_disabling_echo
hermes_launch.shutil.which = lambda _: str(location / "codex")
status = cli.main(sys.argv[3:])
print("Diagnostics still usable.", file=sys.stderr, flush=True)
if phase in ("signal", "signal-setting-echo"):
    print("Live terminal still usable.", flush=True)
raise SystemExit(status)
"""
