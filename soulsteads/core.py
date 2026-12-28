"""Safe local agent-home operations using only the Python standard library."""

from __future__ import annotations

import json
import os
import re
import secrets
import shlex
import shutil
import stat
import subprocess
import tempfile
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Final

from .paths import agents_dir


class HomeError(Exception):
    """Raised when an agent home cannot be safely operated on."""


_NAME: Final = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_PERSONA_FILES: Final = ("USER.md", "SOUL.md", "AGENTS.md", "MEMORY.md")
_SECRET_NAMES: Final = {".env", "credentials", "credential", "secrets", "secret"}
_MAX_WORKSPACE_FILE: Final = 64 * 1024 * 1024
_WorkspaceFile = tuple[list[tuple[int, int, int, int]], os.stat_result | None, int | None]


def _error(message: str) -> None:
    raise HomeError(message)


def _private_dir(path: Path) -> None:
    path.mkdir(mode=0o700)
    path.chmod(0o700)


def _write_private(path: Path, text: str) -> None:
    """Atomically initialize canonical private files, not native configuration."""
    temporary = path.with_name(f".{path.name}.{secrets.token_hex(16)}.tmp")
    descriptor = -1
    temporary_created = False
    try:
        descriptor = os.open(
            temporary,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
        )
        temporary_created = True
        os.fchmod(descriptor, 0o600)
        data = text.encode("utf-8")
        written = 0
        while written < len(data):
            written += os.write(descriptor, data[written:])
        os.fsync(descriptor)
        os.close(descriptor)
        descriptor = -1
        os.replace(temporary, path)
        temporary_created = False
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        if temporary_created:
            temporary.unlink(missing_ok=True)


def _render(runtime: str) -> dict[str, str]:
    """Obtain runtime files lazily so the core remains independently importable."""
    from soulsteads.runtimes import render

    rendered = render(runtime)
    if not isinstance(rendered, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in rendered.items()
    ):
        _error("runtime renderer returned invalid files")
    return rendered


def _git(
    home: Path, *args: str, check: bool = True, text: bool = True,
    index: Path | None = None, input: bytes | None = None,
) -> subprocess.CompletedProcess:
    environment = os.environ.copy()
    for key in list(environment):
        if key.startswith("GIT_"):
            environment.pop(key)
    if index is not None:
        environment["GIT_INDEX_FILE"] = str(index)
    result = subprocess.run(
        ["git", "-C", str(home), "-c", "core.hooksPath=/dev/null", *args],
        input=input,
        text=text,
        capture_output=True,
        check=False,
        env=environment,
    )
    if check and result.returncode:
        stderr = result.stderr
        if isinstance(stderr, bytes):
            stderr = stderr.decode("utf-8", "replace")
        raise HomeError(stderr.strip() or "Git command failed")
    return result


def _git_bytes(
    home: Path, *args: str, check: bool = True, index: Path | None = None,
    input: bytes | None = None,
) -> subprocess.CompletedProcess[bytes]:
    return _git(home, *args, check=check, text=False, index=index, input=input)


def _check_name(name: str) -> None:
    if not isinstance(name, str) or not _NAME.fullmatch(name):
        _error("name must be a single lowercase slug")


def _check_safe_ancestors(path: Path) -> None:
    for ancestor in (path, *path.parents):
        if ancestor.exists() and ancestor.is_symlink():
            _error(f"symlinked path is not allowed: {ancestor}")


def _check_not_nested_git(path: Path) -> None:
    for ancestor in (path, *path.parents):
        if (ancestor / ".git").exists():
            _error("agent home cannot be created inside an existing Git repository")


def _safe_relative(relative: str) -> Path:
    candidate = Path(relative)
    if (
        candidate.is_absolute()
        or ".." in candidate.parts
        or "." in candidate.parts
        or not candidate.parts
    ):
        _error("unsafe runtime file path")
    return candidate


def _assert_regular_tree(root: Path, home_links: bool = False) -> None:
    """Reject symlinks and special files below a home before Git may see them."""
    for entry in root.rglob("*"):
        if entry.is_symlink():
            from .runtimes import SKILL_LINKS

            relative = entry.relative_to(root).as_posix()
            if (
                home_links
                and relative in SKILL_LINKS
                and os.readlink(entry) == SKILL_LINKS[relative]
                and not (root / "skills").is_symlink()
                and (root / "skills").is_dir()
            ):
                continue
            _error(f"symlink is not allowed: {entry}")
        mode = entry.lstat().st_mode
        if not (stat.S_ISREG(mode) or stat.S_ISDIR(mode)):
            _error(f"special file is not allowed: {entry}")


def _validate_home(
    home: Path, *, reader: Callable[[Path], str | None] | None = None
) -> dict:
    home = Path(home)
    if home.is_symlink() or not home.is_dir():
        _error("home must be a non-symlink directory")
    _check_safe_ancestors(home)
    if not (home / ".git").is_dir() or (home / ".git").is_symlink():
        _error("home must be a standalone Git repository")
    _check_not_nested_git(home.parent)
    parent_git = _git(
        home, "rev-parse", "--show-superproject-working-tree", check=False
    ).stdout.strip()
    if parent_git:
        _error("nested Git repositories are not agent homes")
    _assert_regular_tree(home, home_links=True)
    manifest = home / "soulsteads.json"
    if manifest.is_symlink() or not manifest.is_file():
        _error("missing manifest")
    try:
        text = (
            reader(manifest)
            if reader is not None
            else manifest.read_text(encoding="utf-8")
        )
        if text is None:
            raise HomeError("missing manifest")
        value = json.loads(text)
    except (OSError, json.JSONDecodeError) as exc:
        raise HomeError("invalid manifest") from exc
    from .runtimes import RUNTIMES

    if (
        not isinstance(value, dict)
        or type(value.get("schema_version")) is not int
        or value.get("schema_version") != 1
        or not isinstance(value.get("name"), str)
        or not _NAME.fullmatch(value["name"])
        or value.get("runtime") not in RUNTIMES
    ):
        _error("unsupported manifest schema")
    from .learning import validate as validate_learning

    validate_learning(value.get("learning"))
    from .memory_automation import effective_policy, validate as validate_automation

    validate_automation(value.get("hindsight_automation"), value.get("hindsight"))
    effective_policy(value.get("hindsight_policy", {}))
    return value


def load(home: Path) -> dict:
    """Return a validated agent manifest; never treats arbitrary directories as homes."""
    return _validate_home(Path(home))


def _secret_path(path: Path) -> bool:
    return any(
        part.lower().startswith(".env")
        or part.lower().split(".")[0] in _SECRET_NAMES
        or part.lower() in {"auth.json", "id_rsa", "id_ed25519"}
        or part.lower().endswith((".pem", ".key", ".p12", ".pfx"))
        for part in path.parts
    )


def _nonportable_skill_entry(name: str) -> bool:
    """Recognize runtime and credential names before reading a skill entry."""
    lower = name.lower()
    return (
        _secret_path(Path(lower))
        or lower in {
            ".cache", "cache", "caches", ".runtime", ".logs", "logs", ".sessions", "sessions",
            ".transcripts", "transcripts", "transcript.json", "transcript.jsonl", "state.db",
            "session.db", "sessions.db", "credential_pool.json", "oauth.json",
        }
        or lower.endswith((".log", ".log.gz"))
    )


def _workspace_file_path(path: str) -> bool:
    """Recognize a canonical, non-private workspace path, without filesystem I/O."""
    if not isinstance(path, str) or not path.startswith("workspace/"):
        return False
    parts = path.split("/")
    return (
        not any(part in {"", ".", ".."} for part in parts)
        and not any(ord(char) < 32 or ord(char) == 127 or char == "\\" for char in path)
        and not _secret_path(Path(path))
        and not any(
            part.lower().startswith(("credentials", "secrets"))
            or part.lower() in {
                ".git", ".gitmodules", ".gitattributes", ".runtime", ".cache",
                "sessions", ".claude", ".codex", ".opencode", ".pi", ".agents",
            }
            for part in parts[1:]
        )
    )


def _allowed_path(path: str) -> bool:
    if path.startswith("workspace/"):
        return False
    candidate = _safe_relative(path)
    if _secret_path(candidate):
        return False
    try:
        from soulsteads.runtimes import RUNTIMES

        runtime_paths = {key for runtime in RUNTIMES for key in _render(runtime)}
    except (ImportError, ValueError):
        runtime_paths = set()
    from .runtimes import SKILL_LINKS

    return (
        str(candidate)
        in {
            *_PERSONA_FILES,
            "soulsteads.json",
            ".gitignore",

            ".mcp.json",
            ".pi/mcp.json",
            "LEARNING.md",
            ".codex/hooks.json",
            ".opencode/plugins/soulsteads-memory.js",
            ".pi/extensions/soulsteads-memory.ts",
            "opencode.jsonc",
            *runtime_paths,
            *SKILL_LINKS,
        }
        or candidate.parts[0] == "skills"

    )


def _assert_clean(home: Path) -> None:
    status = _git(home, "status", "--porcelain", "--untracked-files=all").stdout
    if status:
        _error("home has dirty or untracked changes")


def _assert_no_worktree_hardlinks(home: Path) -> None:
    """Keep Git patch application from modifying an externally linked worktree file."""
    for entry in home.rglob("*"):
        if entry.relative_to(home).parts[0] == ".git":
            continue
        metadata = entry.lstat()
        if stat.S_ISREG(metadata.st_mode) and metadata.st_nlink != 1:
            _error(f"hardlinked worktree file is not allowed: {entry}")


def _open_workspace_file(home: Path, path: str, lifetime: ExitStack) -> _WorkspaceFile:
    """Bind the lexical Home-to-leaf chain, including a tracked deletion's absence."""
    from .hermes_import import _open_dir
    from .publication import _identity

    parts = path.split("/")
    try:
        with ExitStack() as dirs:
            directory, chain = _open_dir(home)
            dirs.callback(os.close, directory)
            for part in parts[:-1]:
                try:
                    directory = os.open(
                        part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory
                    )
                except FileNotFoundError:
                    return chain, None, None
                dirs.callback(os.close, directory)
                info = os.fstat(directory)
                chain.append((info.st_dev, info.st_ino, info.st_mode, info.st_uid))
                try:
                    os.stat(".git", dir_fd=directory, follow_symlinks=False)
                except FileNotFoundError:
                    pass
                else:
                    _error("workspace selection crosses a nested Git repository")
            leaf = parts[-1]
            try:
                info = os.stat(leaf, dir_fd=directory, follow_symlinks=False)
            except FileNotFoundError:
                return chain, None, None
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                _error("workspace selection must be a regular single-link file")
            if info.st_size > _MAX_WORKSPACE_FILE:
                _error("workspace file exceeds the 64 MiB limit")
            fd = os.open(leaf, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
            lifetime.callback(os.close, fd)
            if _identity(os.fstat(fd)) != _identity(info):
                _error("workspace selection changed while opening")
            return chain, info, fd
    except OSError as exc:
        raise HomeError("cannot safely open workspace selection") from exc


def _read_workspace_file(fd: int, info: os.stat_result) -> bytes:
    from .publication import _identity

    # A bounded read protects against growth after the pre-open size check.
    with os.fdopen(os.dup(fd), "rb") as source:
        data = source.read(info.st_size + 1)
    if len(data) != info.st_size or _identity(os.fstat(fd)) != _identity(info):
        _error("workspace selection changed while reading")
    return data


def _verify_workspace_files(home: Path, files: dict[str, _WorkspaceFile]) -> None:
    from .publication import _identity

    for path, (chain, info, fd) in files.items():
        try:
            with ExitStack() as binding:
                current_chain, current, _ = _open_workspace_file(home, path, binding)
                if current_chain == chain:
                    if info is None and current is None:
                        continue
                    if (
                        info is not None
                        and current is not None
                        and fd is not None
                        and _identity(info) == _identity(current) == _identity(os.fstat(fd))
                    ):
                        continue
        except HomeError as exc:
            raise HomeError("workspace selection changed before commit") from exc
        _error("workspace selection changed before commit")


def _workspace_git_operation_in_progress(home: Path) -> bool:
    git_dir = home / ".git"
    # Git can retain REBASE_HEAD after a successful rebase. Only the rebase
    # state directories indicate that the operation is still in progress.
    if any(os.path.lexists(git_dir / name) for name in (
        "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD",
        "rebase-merge", "rebase-apply", "sequencer",
    )):
        return True

    storage = _git(home, "config", "--local", "--get", "extensions.refStorage", check=False)
    if storage.returncode == 1 and not storage.stderr:
        return False
    if storage.returncode != 0:
        _error(storage.stderr.strip() or "cannot determine Git reference storage")
    backend = storage.stdout.strip()
    if backend == "files":
        return False
    if backend != "reftable":
        _error("cannot determine Git reference storage")

    # Reftable can put both operation refs outside the filesystem namespace.
    # An exact lookup also prevents a same-named branch from matching.
    for name in ("CHERRY_PICK_HEAD", "REVERT_HEAD"):
        result = _git(home, "show-ref", "--exists", name, check=False)
        if result.returncode == 0:
            return True
        if result.returncode != 2:
            detail = result.stderr.strip() or f"Git exited with status {result.returncode}"
            _error(f"cannot check Git operation state for {name}: {detail}")
    return False


def _require_idle_workspace_git(home: Path) -> None:
    if _workspace_git_operation_in_progress(home):
        _error(
            "workspace selection cannot run during a Git merge, cherry-pick, revert or rebase. "
            "Finish the Git operation, then retry the workspace selection."
        )


@contextmanager
def _workspace_index(home: Path) -> Iterator[Path]:
    """Keep tentative Git staging separate while excluding writers to the real index."""
    index = home.absolute() / ".git" / "index"
    lock = index.with_name("index.lock")
    try:
        descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        raise HomeError("Git index is locked; finish the other Git operation and retry") from exc
    except OSError as exc:
        raise HomeError("cannot lock the Git index") from exc
    try:
        os.close(descriptor)
        _require_idle_workspace_git(home)
        with tempfile.TemporaryDirectory(prefix="workspace-index-", dir=index.parent) as directory:
            temporary = Path(directory) / "index"
            try:
                shutil.copy2(index, temporary)
            except FileNotFoundError:
                _git(home, "read-tree", "--empty", index=temporary)
            yield temporary
            try:
                os.replace(temporary, index)
            except OSError as exc:
                raise HomeError(
                    "workspace commit completed but the index could not be installed. "
                    "Inspect git log -1 and git status before retrying."
                ) from exc
    finally:
        lock.unlink()


def _workspace_ref_guard(
    home: Path, index: Path, head: str, branch: str,
) -> tuple[tuple[str, str], Path]:
    """Require Git to prepare the commit against the original locked refs."""
    hook = index.with_name("reference-transaction")
    checked = index.with_name("ref-guard-checked")
    prepared = index.with_name("ref-guard-prepared")
    published = index.with_name("ref-guard-published")
    hook.write_text(
        "#!/bin/sh\n"
        f"prepared={shlex.quote(str(prepared))}\n"
        f"published={shlex.quote(str(published))}\n"
        'case "$1" in\n'
        '    committed)\n'
        '        if [ -s "$prepared" ] && [ ! -e "$published" ]; then\n'
        '            IFS= read -r revision < "$prepared" && printf "%s\\n" "$revision" > "$published"\n'
        '            exit $?\n'
        '        fi\n'
        '        exit 0 ;;\n'
        '    prepared) ;;\n'
        '    *) exit 0 ;;\n'
        'esac\n'
        'reject() { printf "%s\\n" "Git history changed before workspace commit" >&2; exit 1; }\n'
        f"expected_head={shlex.quote(head)}\n"
        f"expected_branch={shlex.quote(branch)}\n"
        f"zero={'0' * len(head)}\n"
        # Git removes AUTO_MERGE in a separate transaction after committing HEAD.
        'if [ -f "$published" ]; then\n'
        '    read -r previous next ref || reject\n'
        '    [ "$previous" = "$zero" ] && [ "$next" = "$zero" ] && [ "$ref" = AUTO_MERGE ] || reject\n'
        '    if read -r extra; then reject; fi\n'
        '    exit 0\n'
        'fi\n'
        "saw_head=\nsaw_branch=\nrevision=\n"
        'while read -r previous next ref; do\n'
        # Git 2.47 can report a zero old ID on the attached HEAD reflog
        # row. The branch must still match the opening commit, and its
        # symbolic target is verified under Git's prepared locks below.
        '    if [ "$previous" != "$expected_head" ]; then\n'
        '        [ "$ref" = HEAD ] && [ -n "$expected_branch" ] && [ "$previous" = "$zero" ] || reject\n'
        '    fi\n'
        '    [ -z "$revision" ] || [ "$revision" = "$next" ] || reject\n'
        '    revision=$next\n'
        '    case "$ref" in\n'
        '        HEAD) [ -z "$saw_head" ] || reject; saw_head=1 ;;\n'
        '        "$expected_branch") [ -n "$expected_branch" ] && [ -z "$saw_branch" ] || reject; saw_branch=1 ;;\n'
        '        *) reject ;;\n'
        '    esac\n'
        'done\n'
        # Newer Git omits the reflog-only HEAD row for an attached branch.
        # Read its symbolic target while Git still holds the prepared locks.
        'if current_branch=$(git symbolic-ref --quiet HEAD </dev/null); then\n'
        '    [ "$saw_branch" = 1 ] && [ "$current_branch" = "$expected_branch" ] || reject\n'
        'else\n'
        '    [ "$?" = 1 ] && [ -z "$expected_branch" ] && [ "$saw_head" = 1 ] || reject\n'
        'fi\n'
        # Verify-only update-ref reports a zero new object on these Git versions.
        'if [ "$revision" != "$zero" ] && [ "$revision" != "$expected_head" ]; then\n'
        '    printf "%s\\n" "$revision" > "$prepared" || reject\n'
        'fi\n'
        f": > {shlex.quote(str(checked))}\n",
        encoding="utf-8",
    )
    hook.chmod(0o700)
    options = "-c", f"core.hooksPath={index.parent}"
    # A verify-only transaction runs the guard without writing any reference.
    # Refuse if this Git did not run the hook instead of committing unguarded.
    _git_bytes(
        home, *options, "update-ref", "--stdin", index=index,
        input=f"start\nverify HEAD {head}\nprepare\nabort\n".encode("ascii"),
    )
    if not checked.is_file():
        _error("Git did not run the workspace commit guard")
    return options, published


def _finish_workspace_commit(
    home: Path, index: Path, opening: str, branch: str, receipt: Path,
    result: subprocess.CompletedProcess[str],
) -> tuple[str, str | None]:
    try:
        revision = receipt.read_text(encoding="ascii").strip()
    except FileNotFoundError:
        if result.returncode:
            _error(result.stderr.strip() or "Git command failed")
        _error("Git did not confirm the workspace commit. Inspect git log -1 and git status before retrying.")
    if len(revision) != len(opening) or not re.fullmatch(r"[0-9a-f]+", revision):
        _error("Git returned an invalid workspace commit receipt. Inspect git log -1 and git status before retrying.")
    current = _git(home, "rev-parse", "--verify", "HEAD", check=False)
    symbolic = _git(home, "symbolic-ref", "--quiet", "HEAD", check=False)
    parents = _git(home, "show", "-s", "--format=%P", revision, check=False)
    comparison = _git(home, "diff", "--cached", "--quiet", revision, index=index, check=False)
    if (
        current.returncode or current.stdout.strip() != revision
        or symbolic.returncode != (0 if branch else 1) or symbolic.stdout.strip() != branch
        or parents.returncode or parents.stdout.strip() != opening
        or comparison.returncode
    ):
        _error(
            f"Git recorded workspace commit {revision} but its index could not be safely installed. "
            "Inspect git log -1 and git status before retrying."
        )
    if result.returncode:
        return revision, (
            f"Git recorded workspace commit {revision} and its index was installed, "
            "but Git reported a later failure. Inspect git status before retrying."
        )
    return revision, None


def _staged_names(home: Path, index: Path | None) -> list[str]:
    result = _git_bytes(
        home, "diff", "--cached", "--no-renames", "--ignore-submodules=none",
        "--name-only", "-z", index=index,
    )
    return os.fsdecode(result.stdout).split("\0")[:-1]


def commit(
    home: Path,
    message: str | None = None,
    *,
    workspace_files: tuple[str, ...] | list[str] = (),
) -> str:
    """Commit the identity allowlist and any workspace files selected for this commit."""
    home = Path(home)
    _validate_home(home)
    if message is not None and (not isinstance(message, str) or not message.strip()):
        _error("commit message must not be empty")
    selected = set(workspace_files)
    if any(not _workspace_file_path(path) for path in selected):
        _error("workspace selection must be a non-private Home-relative file path")
    with ExitStack() as lifetime:
        files = {path: _open_workspace_file(home, path, lifetime) for path in sorted(selected)}
        index = lifetime.enter_context(_workspace_index(home)) if files else None
        revision, diagnostic = _commit_selected(home, message, files, index)
    if diagnostic:
        _error(diagnostic)
    return revision or _git(home, "rev-parse", "HEAD").stdout.strip()


def _commit_selected(
    home: Path, message: str | None, files: dict[str, _WorkspaceFile], index: Path | None,
) -> tuple[str | None, str | None]:
    selected = files.keys()
    original_head = _git(home, "rev-parse", "HEAD").stdout.strip() if selected else None
    branch = ""
    if original_head is not None:
        symbolic = _git(home, "symbolic-ref", "--quiet", "HEAD", check=False)
        if symbolic.returncode not in (0, 1):
            _error("cannot identify the current Git branch")
        branch = symbolic.stdout.strip()
    tracked: set[str] = set()
    if selected:
        tracked = set(_git(
            home, "ls-tree", "-rz", "--name-only", original_head, "--", "workspace/"
        ).stdout.split("\0")[:-1])
    exists = {path for path, (_, info, _) in files.items() if info is not None}
    if selected - exists - tracked:
        _error("workspace selection does not name an existing or tracked file")

    def allowed(path: str) -> bool:
        return path in selected or _allowed_path(path)

    if any(not allowed(path) for path in _staged_names(home, index)):
        _error("index contains unsafe paths")
    candidates = os.fsdecode(_git_bytes(
        home, "ls-files", "--cached", "--others", "--exclude-standard", "-z", index=index,
    ).stdout).split("\0")[:-1]
    if exists and any(
        path.startswith(file + "/") or file.startswith(path + "/")
        for file in exists for path in tracked
    ):
        _error("workspace selection would replace a tracked file or directory; record deletions first")
    paths = sorted({path for path in candidates if _allowed_path(path)})
    if not paths and not selected:
        _error("no safe agent files to commit")
    index_records = []
    zero = ""
    if selected - exists:
        assert original_head is not None
        zero = "0" * len(original_head)
    for path, (_, info, fd) in files.items():
        if info is None:
            mode, oid = "0", zero
        else:
            # Hash admitted bytes, not a pathname Git would reopen or filter.
            assert fd is not None
            mode = "100755" if info.st_mode & stat.S_IXUSR else "100644"
            oid = _git_bytes(
                home, "hash-object", "-w", "--stdin", input=_read_workspace_file(fd, info)
            ).stdout.decode("ascii").strip()
        index_records.append(os.fsencode(f"{mode} {oid}\t{path}\0"))
    _verify_workspace_files(home, files)
    if paths:
        _git(home, "--literal-pathspecs", "add", "-A", "--", *paths, index=index)
    if index_records:
        _verify_workspace_files(home, files)
        _git_bytes(home, "update-index", "-z", "--index-info", index=index, input=b"".join(index_records))
    staged = _staged_names(home, index)
    if not staged:
        _error("no changes to commit")
    if any(not allowed(path) for path in staged):
        _error("index contains unsafe paths")
    if message is None:
        noun = "file" if len(staged) == 1 else "files"
        message = f"Update agent home ({len(staged)} {noun})"
    if original_head is None:
        _git(home, "commit", "-m", message)
        return None, None
    assert index is not None
    options, published = _workspace_ref_guard(home, index, original_head, branch)
    _verify_workspace_files(home, files)
    _require_idle_workspace_git(home)
    result = _git(home, *options, "commit", "-m", message, index=index, check=False)
    return _finish_workspace_commit(home, index, original_head, branch, published, result)


def history(home: Path) -> str:
    home = Path(home)
    _validate_home(home)
    return _git(home, "log", "--format=%H %s").stdout


def _apply_index_patch(home: Path, patch: bytes, *, reverse: bool = False) -> None:
    result = subprocess.run(
        ["git", "-C", str(home), "-c", "core.hooksPath=/dev/null", "apply", "--index",
         *(["--reverse"] if reverse else [])],
        input=patch,
        umask=0o077,
        capture_output=True,
        check=False,
        env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
    )
    if result.returncode:
        detail = result.stderr.decode("utf-8", "replace").strip()
        raise HomeError(detail or "Git could not apply the patch")


def revert(home: Path, revision: str) -> str:
    """Restore the managed Home snapshot without writing into the workspace."""
    home = Path(home)
    _validate_home(home)
    if not isinstance(revision, str) or not re.fullmatch(
        r"[0-9a-fA-F]{7,40}", revision
    ):
        _error("revision must be a hexadecimal commit id")
    _assert_clean(home)
    _assert_no_worktree_hardlinks(home)
    original_head = _git(home, "rev-parse", "HEAD").stdout.strip()
    if _git(
        home, "merge-base", "--is-ancestor", revision, original_head, check=False
    ).returncode:
        _error("revision must be an ancestor")
    tree = _git(home, "ls-tree", "-rz", revision).stdout.split("\0")[:-1]
    for entry in tree:
        mode, _, remainder = entry.partition(" ")
        _, _, name = remainder.partition("\t")
        if name == "workspace" or name.startswith("workspace/"):
            continue
        from .runtimes import SKILL_LINKS

        if mode == "120000":
            if (
                name not in SKILL_LINKS
                or _git(home, "show", f"{revision}:{name}").stdout != SKILL_LINKS[name]
            ):
                _error("historical tree contains unsafe symlinks")
        elif mode not in ("100644", "100755"):
            _error("historical tree contains unsupported file modes")
        if not _allowed_path(name):
            _error("historical tree contains unsafe paths")
    # Exclude workspace files from both the preflight and the applied patch.
    managed = ("--", ".", ":(top,exclude)workspace")
    changed = _git(
        home, "diff", "--no-renames", "--ignore-submodules=none", "--name-only", "-z",
        revision, original_head, *managed,
    ).stdout.split("\0")[:-1]
    if any(not _allowed_path(name) for name in changed):
        _error("historical tree contains unsafe paths")
    if not changed:
        _error("no managed Home changes to restore; that snapshot is already checked out")
    # Keep the reverse patch as bytes to preserve CRLF in managed settings.
    patch = _git_bytes(
        home, "diff", "--binary", "--no-renames", "--no-ext-diff", "--no-textconv",
        revision, original_head, *managed,
    ).stdout
    try:
        _apply_index_patch(home, patch, reverse=True)
    except HomeError as exc:
        raise HomeError(f"cannot restore revision: {exc}") from exc
    try:
        _git(home, "commit", "-m", f"Restore {revision}")
    except (HomeError, OSError) as exc:
        # Do not undo concurrent changes. Git apply also checks the affected
        # worktree files against their staged preimages when using --index.
        try:
            if (
                _git(home, "rev-parse", "HEAD").stdout.strip() != original_head
                or _git(home, "diff", "--cached", "--quiet", revision, *managed, check=False).returncode
                or _git(home, "diff", "--quiet", *managed, check=False).returncode
            ):
                raise HomeError("Git state changed before rollback")
            _assert_no_worktree_hardlinks(home)
            _apply_index_patch(home, patch)
        except (HomeError, OSError) as rollback:
            raise HomeError(
                f"restore commit failed: {exc}; rollback could not be completed: "
                f"{rollback}. Inspect git status and the staged diff before retrying."
            ) from exc
        raise HomeError(f"restore commit failed; previous snapshot restored: {exc}") from exc
    return _git(home, "rev-parse", "HEAD").stdout.strip()


def configure(home: Path, runtime: str) -> None:
    """Change runtime selection through the checked manifest publication path."""
    from .native_config import configure_runtime

    configure_runtime(home, runtime)


def install_skill(home: Path, source: Path) -> Path:
    home = Path(home)
    _validate_home(home)
    source = Path(source)
    if source.is_symlink() or not source.is_dir():
        _error("skill source must be a local non-symlink directory")
    _check_safe_ancestors(source)
    _assert_regular_tree(source)
    skill_file = source / "SKILL.md"
    if not skill_file.is_file() or skill_file.is_symlink():
        _error("skill source requires SKILL.md")
    text = skill_file.read_text(encoding="utf-8")
    frontmatter = re.match(r"\A---\s*\n(.*?)\n---\s*\n", text, re.DOTALL)
    if not frontmatter:
        _error("SKILL.md requires YAML frontmatter")
    fields = dict(
        re.findall(
            r"^([A-Za-z][\w-]*):\s*(.+?)\s*$", frontmatter.group(1), re.MULTILINE
        )
    )
    name = fields.get("name", "")
    # Accept only matching quotes around a literal slug; do not decode YAML escapes.
    if len(name) >= 2 and name[0] in "\"'" and name[-1] == name[0]:
        name = name[1:-1]
    if not _NAME.fullmatch(name) or not fields.get("description", "").strip():
        _error("skill frontmatter requires slug name and description")
    for entry in source.rglob("*"):
        relative = entry.relative_to(source)
        if any(part.startswith(".git") for part in relative.parts) or _secret_path(
            relative
        ):
            _error("skill source contains forbidden path")
    destination = home / "skills" / name
    if destination.exists() or destination.is_symlink():
        _error("skill already exists")
    shutil.copytree(source, destination, copy_function=shutil.copy2)
    for entry in destination.rglob("*"):
        if entry.is_file():
            entry.chmod(0o700 if entry.stat().st_mode & stat.S_IXUSR else 0o600)
        elif entry.is_dir():
            entry.chmod(0o700)
    destination.chmod(0o700)
    return destination


def create(
    name: str,
    runtime: str,
    path: Path | None = None,
    base: Path | None = None,
    with_skills: bool = True,
    *,
    learning: dict | None = None,
) -> Path:
    """Create a fresh standalone, private, generated agent Git repository."""
    _check_name(name)
    if not isinstance(runtime, str) or not runtime:
        _error("runtime must be a nonempty string")
    target = (
        Path(path)
        if path is not None
        else (
            Path(base) if base is not None else agents_dir()
        )
        / name
    )
    if target.exists() or target.is_symlink():
        _error("refusing to adopt or overwrite an existing path")
    _check_safe_ancestors(target.parent)
    _check_not_nested_git(target.parent)
    from .runtimes import RUNTIMES, digest, render, render_all
    from .templates import DOCUMENTS

    if runtime not in RUNTIMES:
        _error("unsupported runtime")
    from .learning import validate as validate_learning

    if learning is None:
        learning = {"mode": "off", "skills": []}
    validate_learning(learning)
    available = {"starter", "skill-maintenance"} if with_skills else set()
    if any(name not in available for name in learning["skills"]):
        _error("learning scope requires existing local skill files")
    rendered = render_all(DOCUMENTS, learning=learning)
    native_owned = None
    if runtime == "soulsteads":
        from . import native_harness

        rendered.update(render("soulsteads", DOCUMENTS, learning=learning))
        text, native_owned = native_harness.plan(
            {"name": name}, None, "LEARNING.md" in rendered
        )
        rendered[native_harness.FILE] = text
    # pathlib's parents=True uses the process umask on intermediate
    # directories. Create only missing parents with private permissions.
    missing = []
    ancestor = target.parent
    while not ancestor.exists():
        missing.append(ancestor)
        ancestor = ancestor.parent
    for directory in reversed(missing):
        directory.mkdir(mode=0o700, exist_ok=True)
    target.parent.mkdir(mode=0o700, exist_ok=True)
    _private_dir(target)
    try:
        from .templates import DOCUMENTS, SKILL_MAINTENANCE, STARTER

        for filename, content in DOCUMENTS.items():
            _write_private(target / filename, content)
        _write_private(
            target / ".gitignore",
            ".env\n.env.*\ncredentials*\nsecrets*\n*.key\n*.pem\nauth.json\nworkspace/*\n!workspace/.gitkeep\n.runtime/\n.cache/\nsessions/\n.claude/settings.local.json\n.claude/projects/\n.pi/sessions/\n.codex/sessions/\n.opencode/node_modules/\n",
        )
        workspace = target / "workspace"
        _private_dir(workspace)
        _write_private(workspace / ".gitkeep", "")
        skills = target / "skills"
        _private_dir(skills)
        _write_private(skills / ".gitkeep", "")
        from .runtimes import SKILL_LINKS

        for relative, link in SKILL_LINKS.items():
            alias = target / relative
            alias.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            alias.symlink_to(link, target_is_directory=True)
        if with_skills:
            for skill_name, content in (
                ("starter", STARTER),
                ("skill-maintenance", SKILL_MAINTENANCE),
            ):
                starter = skills / skill_name
                _private_dir(starter)
                _write_private(starter / "SKILL.md", content)
        # Git inherits the caller's umask; create its root privately so newly
        # created and imported Homes satisfy the verifier without target repair.
        _private_dir(target / ".git")
        _git(target, "init", "--quiet")
        _git(target, "config", "user.name", "Soulsteads")
        _git(target, "config", "user.email", "soulsteads@localhost")
        manifest = {
            "schema_version": 1,
            "name": name,
            "runtime": runtime,
            "learning": learning,
            "managed_files": {p: digest(text) for p, text in rendered.items()},
        }
        if native_owned is not None:
            from . import native_harness

            manifest["shared_owned"] = {"soulsteads": native_owned}
            manifest["managed_files"][native_harness.FILE] = native_harness.digest_owned(native_owned)
        from .publication import publish_fresh

        publish_fresh(
            target,
            {
                **rendered,
                "soulsteads.json": json.dumps(manifest, indent=2) + "\n",
            },
        )
        _git(target, "add", "--", ".")
        _git(target, "commit", "--quiet", "-m", "Initialize agent home")
    except Exception:
        shutil.rmtree(target, ignore_errors=True)
        raise
    return target
