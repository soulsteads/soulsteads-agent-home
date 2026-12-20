"""The terminal link only runs a freshly approved, in-memory selection."""

import errno
import io
import os
import signal
import unittest
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from unittest.mock import Mock, patch

from soulsteads import hermes_session
from soulsteads.core import HomeError


def plan(token, *, identity="source", blockers=()):
    return {"link": {
        "review_id": token, "source_identity": identity, "blocking_capabilities": list(blockers),
    }}, object()


class HermesSessionTests(unittest.TestCase):
    def session(self, lines, select, *, cleanup_error=None):
        terminal = Mock()
        terminal.buffer = Mock(wraps=io.BytesIO(lines))
        terminal.buffer.fileno.return_value = 0
        terminal.isatty.return_value = True
        termios = Mock(ECHO=1, ECHONL=2, TCSANOW=0)
        termios.tcgetattr.return_value = [0, 0, 0, 3]
        output, errors = io.StringIO(), io.StringIO()
        output.isatty = lambda: True
        tasks = []

        def execute(_plan, token, *, task, json_events):
            tasks.append((token, bytes(task)))
            return 0

        with (
            patch.object(hermes_session.sys, "stdin", terminal),
            patch.object(hermes_session, "_terminal_input", return_value=nullcontext(terminal.buffer)),
            patch.dict(hermes_session.sys.modules, {"termios": termios}),
            patch.object(hermes_session, "_check_terminal"),
            patch.object(hermes_session, "launch", side_effect=cleanup_error or execute),
            redirect_stdout(output),
            redirect_stderr(errors),
        ):
            self.assertEqual(hermes_session.run_session(select, {"profile": "reviewer"}), 0)
        return output.getvalue(), errors.getvalue(), tasks

    def test_hangup_during_wakeup_fd_installation_restores_signal_state(self):
        read_fd, write_fd = os.pipe()
        self.addCleanup(os.close, read_fd)
        self.addCleanup(os.close, write_fd)
        os.set_blocking(write_fd, False)
        set_wakeup_fd = signal.set_wakeup_fd
        previous = set_wakeup_fd(write_fd)
        self.addCleanup(set_wakeup_fd, previous)
        original_mask = signal.pthread_sigmask(signal.SIG_BLOCK, ())
        original_handler = signal.getsignal(signal.SIGHUP)
        installed = []

        def install_then_hang_up(fd, **options):
            old = set_wakeup_fd(fd, **options)
            if fd != write_fd:
                installed.append(fd)
                signal.raise_signal(signal.SIGHUP)
            return old

        with (
            patch.object(signal, "set_wakeup_fd", side_effect=install_then_hang_up),
            self.assertRaises(hermes_session.TerminalTermination) as caught,
            hermes_session.terminal_signals(session=True),
            hermes_session._terminal_input(Mock()),
        ):
            self.fail("the pending hangup must stop terminal input")
        self.assertEqual(caught.exception.status, 128 + signal.SIGHUP)
        self.assertEqual(signal.pthread_sigmask(signal.SIG_BLOCK, ()), original_mask)
        self.assertIs(signal.getsignal(signal.SIGHUP), original_handler)
        self.assertEqual(set_wakeup_fd(write_fd), write_fd)
        self.assertEqual(len(installed), 1)
        with self.assertRaises(OSError) as closed:
            os.fstat(installed[0])
        self.assertEqual(closed.exception.errno, errno.EBADF)

    def test_echo_restore_error_on_a_live_terminal_is_visible(self):
        class TerminalError(Exception):
            pass

        terminal = Mock(wraps=io.BytesIO(b"complete task\n.\n"))
        terminal.fileno.return_value = 0
        termios = Mock(ECHO=1, ECHONL=2, TCSANOW=0, error=TerminalError)
        termios.tcgetattr.return_value = [0, 0, 0, 3]
        termios.tcsetattr.side_effect = [None, TerminalError(errno.EIO, "synthetic restore failure")]
        with (
            patch.dict(hermes_session.sys.modules, {"termios": termios}),
            patch.object(hermes_session, "_terminal_lost", return_value=False),
            redirect_stdout(io.StringIO()),
            self.assertRaisesRegex(TerminalError, "synthetic restore failure"),
        ):
            hermes_session._task(terminal)

    def test_lifecycle_rejects_stale_task_and_discards_disconnected_link(self):
        initial, changed = plan("first"), plan("second")
        select = Mock(side_effect=[initial, initial, initial, changed, changed, changed, changed, changed])
        output, errors, tasks = self.session(
            b"run\nlink first\ninspect\nlink first\nrun\nprivate stale task\n.\n"
            b"inspect\nrefresh second\nrun\nprivate approved task\nshow\n.\n"
            b"unlink\nshow\nrun\nrefresh second\nquit\n",
            select,
        )
        self.assertEqual(tasks, [("second", b"private approved task\nshow\n")])
        self.assertNotIn("private", output)
        self.assertIn("Unlinked.", output)
        self.assertIn('"state": "disconnected"', output)
        self.assertIn("selection is stale", errors)
        self.assertIn("approve the exact review ID", errors)
        self.assertEqual(errors.count("link is disconnected"), 2)

    def test_incomplete_task_and_overlong_line_never_launch(self):
        initial = plan("first")
        select = Mock(return_value=initial)
        output, errors, tasks = self.session(
            b"inspect\nlink first\nrun\n" + b"x" * 2500 + b"\n.\nrun\nunfinished\n",
            select,
        )
        self.assertEqual(tasks, [])
        self.assertIn("task exceeds", errors)
        self.assertIn("terminal closed", output)
        self.assertNotIn("unfinished", output)

    def test_inspection_failure_explains_recovery_without_clearing_an_active_link(self):
        error = hermes_session.SelectionInspectionError("selected inputs unavailable")
        initial, restored = plan("first"), plan("restored")
        output, errors, tasks = self.session(
            b"inspect\ninspect\nlink first\ninspect\nrun\nrefresh first\nshow\n"
            b"inspect\nrefresh restored\nquit\n",
            Mock(side_effect=[error, initial, initial, error, error, restored, restored]),
        )
        self.assertEqual(tasks, [])
        self.assertIn('"state": "linked", "approved_review_id": "first"', output)
        self.assertNotIn("Enter task text", output)
        self.assertIn("Refreshed.", output)
        self.assertIn("Restore a moved source", errors)
        self.assertIn("then run inspect and link REVIEW_ID", errors)
        self.assertIn("then run inspect and refresh REVIEW_ID", errors)
        self.assertIn("reopen with explicit --source and --profile", errors)
        self.assertIn("Run inspect to validate the current inputs", errors)
        self.assertIn("approve the exact review ID shown by inspect", errors)

    def test_blockers_and_replaced_id_require_a_new_selection(self):
        initial = plan("first")
        blocked = plan("blocked", blockers=("skills",))
        replacement = plan("new", identity="different")
        output, errors, tasks = self.session(
            b"inspect\nlink blocked\ninspect\nlink first\ninspect\nrefresh new\nquit\n",
            Mock(side_effect=[blocked, blocked, initial, initial, replacement, replacement]),
        )
        self.assertEqual(tasks, [])
        self.assertIn("required capabilities are blocked", errors)
        self.assertIn("source identity changed", errors)
        self.assertNotIn("Refreshed.", output)

    def test_nonterminal_refuses_before_reviewing_the_source(self):
        select = Mock()
        stdin = Mock()
        stdin.isatty.return_value = False
        with patch.object(hermes_session.sys, "stdin", stdin):
            with self.assertRaisesRegex(HomeError, "requires terminal"):
                hermes_session.run_session(select, {})
        select.assert_not_called()

    def test_launch_cleanup_failure_exits_the_terminal_session(self):
        error = hermes_session.LaunchCleanupError("cleanup failed")
        with self.assertRaisesRegex(hermes_session.LaunchCleanupError, "cleanup failed"):
            self.session(
                b"inspect\nlink first\nrun\ntask\n.\nshow\n",
                Mock(return_value=plan("first")),
                cleanup_error=error,
            )
