"""In-memory terminal controls for one explicitly selected Hermes profile."""

import errno
import json
import os
import select as pollable
import signal
import sys
from contextlib import ExitStack, contextmanager

from .core import HomeError
from .hermes_launch import (
    MAX_CONTEXT,
    LaunchCleanupError,
    SelectionInspectionError,
    TerminalTermination,
    launch,
    terminal_signals,
)

# Stay well below the Linux canonical terminal's line limit so overlong
# lines can be refused even if the terminal discards their trailing bytes.
MAX_LINE = 2048
HELP = "Commands: show, inspect, link REVIEW_ID, refresh REVIEW_ID, run, unlink, quit"


class _TerminalInput:
    def __init__(self, stream, wakeup):
        self.fd = stream.fileno()
        self.wakeup = wakeup
        self.pending = bytearray()
        self.poll = pollable.poll()
        self.poll.register(self.fd, pollable.POLLIN)
        self.poll.register(wakeup, pollable.POLLIN)

    def fileno(self):
        return self.fd

    def _read(self, size):
        while True:
            ready = dict(self.poll.poll())
            if self.wakeup in ready:
                os.read(self.wakeup, 4096)
            if self.fd not in ready:
                continue
            # Readiness can change when the terminal flushes its input. Only
            # the read is nonblocking, as stdout may share the same device fd.
            blocking = os.get_blocking(self.fd)
            try:
                os.set_blocking(self.fd, False)
                return os.read(self.fd, size)
            except BlockingIOError:
                continue
            finally:
                os.set_blocking(self.fd, blocking)

    def readline(self, size):
        while len(self.pending) < size and b"\n" not in self.pending:
            chunk = self._read(size - len(self.pending))
            if not chunk:
                break
            self.pending.extend(chunk)
        newline = self.pending.find(b"\n", 0, size)
        length = newline + 1 if newline >= 0 else size
        line = bytes(self.pending[:length])
        del self.pending[:length]
        return line


@contextmanager
def _terminal_input(stream):
    # CPython can receive a signal just before entering a blocking syscall.
    # Its wakeup byte keeps poll readable even if the handler is still pending.
    interrupts = (signal.SIGHUP, signal.SIGTERM, signal.SIGINT)
    previous_mask = signal.pthread_sigmask(signal.SIG_BLOCK, ())
    with ExitStack() as restore:
        restore.callback(signal.pthread_sigmask, signal.SIG_SETMASK, previous_mask)
        try:
            # Keep a signal from interrupting acquisition before the pipe and
            # the old process-wide wakeup fd have registered their cleanup.
            signal.pthread_sigmask(signal.SIG_BLOCK, interrupts)
            read_fd, write_fd = os.pipe()
            restore.callback(os.close, read_fd)
            restore.callback(os.close, write_fd)
            os.set_blocking(read_fd, False)
            os.set_blocking(write_fd, False)
            previous = signal.set_wakeup_fd(write_fd, warn_on_full_buffer=False)
            restore.callback(signal.set_wakeup_fd, previous)
            signal.pthread_sigmask(signal.SIG_SETMASK, previous_mask)
            yield _TerminalInput(stream, read_fd)
        finally:
            signal.pthread_sigmask(signal.SIG_BLOCK, interrupts)

def _line(stream):
    line = stream.readline(MAX_LINE + 1)
    if not line:
        raise EOFError
    if len(line) > MAX_LINE:
        while not line.endswith(b"\n"):
            line = stream.readline(MAX_LINE + 1)
            if not line:
                raise EOFError
        return None
    return line


def _terminal_lost(stream):
    poll = pollable.poll()
    poll.register(stream, pollable.POLLHUP | pollable.POLLERR | pollable.POLLNVAL)
    return bool(poll.poll(0))


def _check_terminal(stream):
    if _terminal_lost(stream):
        raise TerminalTermination(signal.SIGHUP)


def _retire_disconnected_output(stream):
    if stream.closed or not _terminal_lost(stream):
        return
    try:
        # SIGHUP can interrupt a buffered write after the terminal accepted
        # the bytes. Close the lost stream here so Python cannot retry that
        # write at shutdown and replace the hangup status with exit 120.
        stream.close()
    except OSError as exc:
        if exc.errno != errno.EIO or not stream.closed:
            raise


def _task(stream):
    import termios

    task = bytearray()
    rejected = False
    fd = stream.fileno()
    original = termios.tcgetattr(fd)
    quiet = original.copy()
    quiet[3] &= ~(termios.ECHO | termios.ECHONL)

    # Arm cleanup before changing echo. A signal can arrive as soon as
    # tcsetattr takes effect, before the call returns to Python.
    try:
        termios.tcsetattr(fd, termios.TCSANOW, quiet)
        print(
            "Enter task text (input hidden). A line containing only . submits it. Ctrl-C cancels.",
            flush=True,
        )
        while True:
            line = _line(stream)
            if line in (b".\n", b".\r\n"):
                break
            if line is None or len(task) + len(line) > MAX_CONTEXT:
                rejected = True
            if not rejected:
                task.extend(line)
    finally:
        interrupted = sys.exception()
        try:
            termios.tcsetattr(fd, termios.TCSANOW, original)
        except termios.error as exc:
            if exc.args[0] not in (errno.EIO, errno.ENOTTY) or not _terminal_lost(stream):
                raise
            if not isinstance(interrupted, TerminalTermination):
                raise TerminalTermination(signal.SIGHUP) from None
    if rejected:
        raise HomeError("task exceeds 2048 bytes on a line or 1 MiB total; re-enter it")
    if not task.strip():
        raise HomeError("task is empty")
    try:
        task.decode("utf-8")
    except UnicodeError:
        raise HomeError("task must be valid UTF-8") from None
    return task


def _approved(report, token):
    link = report["link"]
    if token != link["review_id"]:
        raise HomeError("approved selection is stale; inspect and approve the current review")
    if link["blocking_capabilities"]:
        raise HomeError("required capabilities are blocked; inspect the current findings")
    return link


def run_session(select, selection, *, json_events=False):
    """Use the existing reviewer and executor without retaining source contents."""
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise HomeError("an active Hermes link requires terminal input and output")
    terminal_outputs = tuple(stream for stream in (sys.stdout, sys.stderr) if stream.isatty())
    try:
        with terminal_signals(session=True), _terminal_input(sys.stdin.buffer) as stream:
            return _control_loop(select, selection, stream, json_events=json_events)
    except TerminalTermination as exc:
        if exc.status == 128 + signal.SIGHUP:
            for stream in terminal_outputs:
                _retire_disconnected_output(stream)
        return exc.status


def _control_loop(select, selection, stream, *, json_events):
    held = None
    inspected = None
    disconnected = False
    print("Hermes link is unlinked. Selection lasts only in this terminal.", flush=True)
    print(HELP, flush=True)
    while True:
        try:
            _check_terminal(stream)
            print("hermes> ", end="", flush=True)
            line = _line(stream)
            if line is None:
                raise HomeError("command exceeds 2048 bytes")
            try:
                words = line.decode("utf-8").split()
            except UnicodeError:
                raise HomeError("command must be valid UTF-8") from None
            if not words:
                continue
            command, *arguments = words
            if command in {"link", "refresh"}:
                if len(arguments) != 1:
                    raise HomeError(f"use {command} REVIEW_ID")
            elif arguments or command not in {"show", "inspect", "run", "unlink", "quit", "help"}:
                raise HomeError(HELP)
            if command == "quit":
                break
            if command == "help":
                print(HELP, flush=True)
                continue
            if command == "show":
                state = "disconnected" if disconnected else "linked" if held else "unlinked"
                details = {} if disconnected else selection
                print(json.dumps({
                    **details, "state": state, "approved_review_id": held[1] if held else None,
                }), flush=True)
                if held:
                    print(
                        "Linked describes this terminal's association. Run inspect to validate the current inputs.",
                        file=sys.stderr, flush=True,
                    )
                continue
            if disconnected:
                raise HomeError("link is disconnected; start a new terminal selection")
            if command == "unlink":
                if held is None:
                    raise HomeError("link is already unlinked")
                held = inspected = None
                select = selection = None
                disconnected = True
                print("Unlinked. This terminal can no longer launch tasks.", flush=True)
                continue
            if command == "inspect":
                inspected = None
                report, _lease = select()
                inspected = report["link"]["review_id"]
                del _lease
                print(json.dumps(report, indent=2), flush=True)
                continue
            if command in {"link", "refresh"}:
                if command == "refresh" and held is None:
                    raise HomeError("link is unlinked; inspect and link first")
                if command == "link" and held is not None:
                    raise HomeError("a selection is linked; use refresh")
                if arguments[0] != inspected:
                    raise HomeError("approve the exact review ID shown by inspect")
                link = _approved(select()[0], arguments[0])
                if held and held[0] != link["source_identity"]:
                    raise HomeError("source identity changed; unlink and select the source again")
                held = link["source_identity"], link["review_id"]
                inspected = None
                print("Linked." if command == "link" else "Refreshed.", flush=True)
                continue
            if held is None:
                raise HomeError("link is unlinked; inspect and link first")
            _approved(select()[0], held[1])
            task = _task(stream)
            try:
                plan = select()
                try:
                    _approved(plan[0], held[1])
                    _check_terminal(stream)
                    print("Starting a fresh native Codex session.", flush=True)
                    status = launch(plan, held[1], task=task, json_events=json_events)
                    print(f"Native Codex exited with status {status}.", flush=True)
                finally:
                    del plan
            finally:
                task.clear()
        except EOFError:
            _check_terminal(stream)
            break
        except KeyboardInterrupt:
            print("\nInterrupted.", flush=True)
        except LaunchCleanupError:
            raise
        except SelectionInspectionError as exc:
            approval = "refresh" if held else "link"
            print(
                f"soulsteads: {exc}\n"
                "Check the source, project and private Codex policy. Restore a moved source to its original "
                f"location, then run inspect and {approval} REVIEW_ID.\n"
                "To select a different source or profile, quit and reopen with explicit --source and --profile, "
                "then run inspect and link REVIEW_ID.",
                file=sys.stderr, flush=True,
            )
        except (HomeError, OSError, ValueError) as exc:
            if isinstance(exc, OSError) and exc.errno in (errno.EIO, errno.ENOTTY):
                _check_terminal(stream)
            print(f"soulsteads: {exc}", file=sys.stderr, flush=True)
    print("Hermes terminal closed.", flush=True)
    return 0
