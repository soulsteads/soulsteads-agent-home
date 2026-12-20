"""Review an explicit Hermes selection and start a fresh private native Codex run."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import tomllib
from contextlib import ExitStack, contextmanager, suppress
from pathlib import Path

from . import hermes_import as hermes
from .core import HomeError
from .mounts import (
    mount_id as _mount_id,
    mounted_path as _mounted_path,
    mounts as _mounts,
    paths_overlap as _paths_overlap,
)
from .publication import publish_file

CODEX_VERSION = "0.179.0"
APP_SERVER_MODE = "app-server-stdio"
MAX_CONTEXT = 1024 * 1024
MAX_PROJECT_INSTRUCTIONS = 32768
MAX_POLICY = 64 * 1024
MAX_SKILL_CATALOG_BYTES = 9500
NATIVE_TMP_ROOT = Path("/tmp")
PROJECTION_PREFIX = "soulsteads-codex-"
NATIVE_NAME = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")
MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}\Z")
RESTRICTION_PROFILES = {
    "high": "soulsteads-linked-high",
    "medium": "soulsteads-linked",
    "low": "soulsteads-linked-low",
}
UNSAFE_SCOPE_CHARACTERS = re.compile(r"[\x00-\x1f\x7f\ud800-\udfff*?\[\]{}\\]")
SYSTEM_DIRECTORIES = tuple(map(Path, (
    "/boot", "/dev", "/etc", "/proc", "/run", "/sys", "/usr", "/bin", "/lib", "/lib64",
)))


def _quote(value):
    return json.dumps(str(value), ensure_ascii=False).replace("\x7f", "\\u007f")


def _overlap(snap, a, b):
    """Use both visible paths and directory identities, including mount aliases."""
    if _paths_overlap(a, b):
        return True
    chain_a, info_a = snap.dirs[a]
    chain_b, info_b = snap.dirs[b]
    return (
        info_a[:2] in (entry[:2] for entry in chain_b)
        or info_b[:2] in (entry[:2] for entry in chain_a)
    )


def _overlaps_write_root(root, resources):
    mounts = _mounts()
    _, device, physical = _mounted_path(root, mounts)
    for resource in resources:
        path = resource.resolve()
        if _paths_overlap(root, path):
            return True
        _, other_device, other_physical = _mounted_path(path, mounts, allow_missing=True)
        if device == other_device and _paths_overlap(physical, other_physical):
            return True
    return False


def _check_inventory(root, mount, label, *, file_mounts=(), max_entries=None):
    def refuse(error):
        raise error

    if any(
        target.is_relative_to(root) and identifier != mount and target not in file_mounts
        for identifier, (_, _, target) in _mounts().items()
    ):
        raise HomeError(f"{label} contains a mounted path")
    count = 0
    for directory, directories, files, fd in os.fwalk(root, onerror=refuse, follow_symlinks=False):
        if _mount_id(fd) != mount:
            raise HomeError(f"{label} contains a mounted path")
        if len(Path(directory).relative_to(root).parts) > 32:
            raise HomeError(f"{label} contains too many nested directories")
        for name in (*directories, *files):
            count += 1
            if max_entries is not None and count > max_entries:
                raise HomeError(f"{label} contains too many entries")
            info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            plain = stat.S_ISDIR(info.st_mode) or (stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
            if not plain or info.st_uid != os.getuid() or info.st_mode & 0o022:
                raise HomeError(f"{label} contains a link, special file, or shared entry")


def _approve_write_root(raw, snap, protected, ambient):
    if not sys.platform.startswith("linux"):
        raise HomeError("low restriction requires Linux to verify the additional write directory")
    root = Path(raw)
    if root.anchor != "/" or ".." in root.parts or UNSAFE_SCOPE_CHARACTERS.search(str(root)):
        raise HomeError("additional write directory must be an exact absolute path without glob syntax")
    snap.directory(root)
    info = snap.dirs[root][1]
    if (
        info[3] != os.getuid() or info[2] & 0o022
        or not os.access(root, os.W_OK | os.X_OK, effective_ids=True, follow_symlinks=False)
    ):
        raise HomeError("additional write directory must be writable only by its owner and owned by you")
    if NATIVE_TMP_ROOT in root.parents and root.relative_to(NATIVE_TMP_ROOT).parts[0].startswith(PROJECTION_PREFIX):
        raise HomeError("additional write directory overlaps a private native projection")

    home = Path.home().resolve()
    private = [home / name for name in (
        ".codex", ".hermes", ".pi", ".opencode", ".claude", ".soulsteads", ".ssh", ".gnupg",
        ".config", ".local/state",
    )]
    private.extend(ambient)
    private.extend(
        Path(value) for name in ("SOULSTEADS_HOME", "XDG_CONFIG_HOME", "XDG_STATE_HOME")
        if (value := os.environ.get(name)) and Path(value).is_absolute()
    )
    if _overlaps_write_root(root, (*private, *SYSTEM_DIRECTORIES)):
        raise HomeError("additional write directory overlaps protected runtime or user state")
    if any(_overlap(snap, root, path) for path in protected):
        raise HomeError("additional write directory overlaps a workspace, source, account, denied path, or MCP policy")

    mounts = _mounts()
    mount, device, physical = _mounted_path(root, mounts)
    if mount != _mounted_path(root.parent, mounts)[0]:
        raise HomeError("select an additional write directory on a filesystem, away from its mount point")
    for path in protected:
        _, other_device, other_physical = _mounted_path(path, mounts)
        if device == other_device and _paths_overlap(physical, other_physical):
            raise HomeError("additional write directory aliases a workspace, source, account, denied path, or MCP policy")
    _check_write_inventory(root, mount)
    return root, mount


def _check_write_inventory(root, mount):
    _check_inventory(root, mount, "additional write directory", max_entries=hermes.MAX_ENTRIES)


def _check_server_account(root):
    mount, _, _ = _mounted_path(root, _mounts())
    _check_inventory(root, mount, "private Codex state", file_mounts=(root / "auth.json",))


def _codex_executable(workspace, denied, write_root):
    command = shutil.which("codex")
    if not command:
        raise HomeError("install the supported Codex CLI and make it available on PATH")
    executable = Path(command).resolve(strict=True)
    if any(executable.is_relative_to(path) for path in (workspace, *denied)) or (
        write_root is not None and _overlaps_write_root(write_root, [executable])
    ):
        raise HomeError("Codex executable must be separate from the reviewed inputs")
    return executable


def _executable_identity(executable):
    info = executable.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise HomeError("approved Codex executable is no longer a regular file")
    return hermes._identity(info)


def _auth_identity(root_fd):
    """Record native account file metadata without opening the credential file."""
    try:
        info = os.stat("auth.json", dir_fd=root_fd, follow_symlinks=False)
    except FileNotFoundError:
        return None
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_nlink != 1
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
        or info.st_size == 0
    ):
        raise HomeError("private Codex sign-in file has unsafe ownership, type, mode, or size")
    return hermes._identity(info)


def _require_absent(snap, path, message):
    """Record an absent setting without opening its file or following links."""
    while True:
        try:
            fd, _ = hermes._open_dir(path.parent)
            break
        except FileNotFoundError:
            path = path.parent
    try:
        os.stat(path.name, dir_fd=fd, follow_symlinks=False)
    except FileNotFoundError:
        snap.absent.add(path)
        return
    finally:
        os.close(fd)
    raise HomeError(message)


def _native_denial_mounts(denied):
    """Avoid mounting inside a denied parent; retain separate lexical aliases."""
    mounts = set()
    for path in denied:
        if denied.isdisjoint(path.parents):
            mounts.add(path)
        elif any(path.is_relative_to(system) for system in SYSTEM_DIRECTORIES):
            raise HomeError("cannot verify nested denied paths under a protected system directory")
    return mounts


def _mcp_policy(raw, source_names, source, workspace, codex_home, *, write_root=None):
    """Accept only explicit, one-to-one, locally approved stdio MCP definitions."""
    if raw is None or len(raw) > MAX_POLICY:
        raise HomeError("native MCP policy is missing or larger than 64 KiB")
    try:
        parsed = tomllib.loads(raw.decode())
        servers = parsed["mcp_servers"]
        if set(parsed) != {"mcp_servers"} or not isinstance(servers, dict):
            raise ValueError()
        if not servers or set(servers) != source_names:
            raise ValueError()
        for name, server in servers.items():
            if not NATIVE_NAME.fullmatch(name) or not isinstance(server, dict):
                raise ValueError()
            if set(server) - {"command", "args", "env", "enabled_tools", "tools"}:
                raise ValueError()
            command = Path(server["command"])
            if not command.is_absolute() or ".." in command.parts:
                raise ValueError()
            canonical = command.resolve(strict=True)
            if (
                not canonical.is_file()
                or any(canonical.is_relative_to(path) for path in (source, workspace, codex_home))
            ):
                raise ValueError()
            args = server.get("args", [])
            if not isinstance(args, list) or any(not isinstance(arg, str) for arg in args):
                raise ValueError()
            env = server.get("env", {})
            if not isinstance(env, dict) or any(
                not NATIVE_NAME.fullmatch(key)
                or not isinstance(value, str)
                or not Path(value).is_absolute()
                for key, value in env.items()
            ):
                raise ValueError()
            if write_root is not None:
                paths = [canonical]
                paths.extend(Path(value) for value in env.values())
                for arg in args:
                    value = arg.partition("=")[2] if arg.startswith("--") and "=" in arg else arg
                    if "/" in value:
                        paths.append(workspace / value)
                if _overlaps_write_root(write_root, paths):
                    raise HomeError("additional write directory overlaps an approved MCP command or explicit resource")
            enabled, tools = server["enabled_tools"], server["tools"]
            if not isinstance(enabled, list) or not enabled or any(
                not isinstance(tool, str) or not NATIVE_NAME.fullmatch(tool) for tool in enabled
            ):
                raise ValueError()
            if not isinstance(tools, dict) or len(enabled) != len(tools) or set(enabled) != set(tools):
                raise ValueError()
            if any(policy != {"approval_mode": "approve"} for policy in tools.values()):
                raise ValueError()
    except (KeyError, OSError, TypeError, ValueError):
        raise HomeError(
            "native MCP policy must name the source servers, absolute trusted stdio "
            "executables, and only explicitly approved enabled tools"
        ) from None
    return servers


class SelectionInspectionError(HomeError):
    """A selected input could not be inspected safely."""


def review(
    name,
    source,
    profile,
    workspace,
    codex_home,
    *,
    model,
    include_memory=False,
    mcp_config=None,
    deny_read=(),
    use_https_proxy=False,
    restriction="medium",
    additional_write_root=None,
    app_server=False,
):
    """Inspect only explicitly selected inputs. Return a redacted review and its lease."""
    source, workspace, codex_home = map(hermes._absolute, (source, workspace, codex_home))
    if not MODEL.fullmatch(model):
        raise HomeError("select an explicit Codex model identifier")
    if restriction not in RESTRICTION_PROFILES:
        raise HomeError("select a low, medium, or high restriction")
    if (restriction == "low") != (additional_write_root is not None):
        raise HomeError("low restriction requires exactly one additional write directory")
    if app_server and not sys.platform.startswith("linux"):
        raise HomeError("private linked app-server requires Linux native permissions")
    proxy = None
    if use_https_proxy:
        proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
        if not proxy:
            raise HomeError("HTTPS proxy explicitly selected but HTTPS_PROXY is unset")
    try:
        snap, selected, _, docs, skills, _, report = hermes._plan(
            name,
            source,
            profile,
            "codex",
            workspace=workspace,
            preview_link=True,
            link_memory=include_memory,
            link_workspace_fallback=False,
        )
        snap.directory(codex_home)
        if snap.dirs[codex_home][1][3] != os.getuid() or snap.dirs[codex_home][1][2] & 0o077:
            raise HomeError("Codex account directory must be owned by you with mode 0700")
        ambient = [Path.home() / ".codex"]
        if os.environ.get("CODEX_HOME"):
            ambient.append(hermes._absolute(os.environ["CODEX_HOME"]))
        if any(
            codex_home.is_relative_to(path.resolve()) or path.resolve().is_relative_to(codex_home)
            for path in ambient
        ):
            raise HomeError("choose a dedicated private Codex account directory")
        if any(_overlap(snap, codex_home, path) for path in (source, workspace)):
            raise HomeError("private Codex account directory must be separate from the source and project")
        account_fd, _ = hermes._open_dir(codex_home)
        try:
            auth_info = _auth_identity(account_fd)
        finally:
            os.close(account_fd)

        # Use an exclusive generated config. User and project config cannot add
        # actions to a reviewed launch. Native project AGENTS.md stays active.
        conflicts = [
            codex_home / name for name in ("config.toml", "AGENTS.md", "AGENTS.override.md", "hooks.json")
        ]
        # macOS exposes its system configuration directory through /etc.
        system_config = Path("/private/etc" if sys.platform == "darwin" else "/etc")
        conflicts.extend((system_config / "codex", system_config / "opt/codex"))
        for path in conflicts:
            _require_absent(snap, path, "existing Codex configuration overlaps the private launch")
        for name in ("skills", "plugins"):
            path = codex_home / name
            if path.is_symlink() or (path.exists() and any(path.iterdir())):
                raise HomeError("Codex account directory contains other skills or plugins")
            if path.is_dir():
                snap.directory(path)
            else:
                _require_absent(snap, path, "Codex account skills or plugins are already configured")
        for parent in (workspace, *workspace.parents):
            for path in (parent / ".codex", parent / ".agents" / "skills", parent / "AGENTS.override.md"):
                _require_absent(snap, path, "use a project without competing Codex settings or skill discovery")
            if parent != workspace:
                _require_absent(
                    snap, parent / "AGENTS.md",
                    "project parent has competing instructions; select a separate project",
                )
        project_doc = snap.read(workspace / "AGENTS.md")
        if project_doc is not None:
            project_doc.decode()
            if len(project_doc) > MAX_PROJECT_INSTRUCTIONS:
                raise HomeError("project instructions exceed Codex's 32768-byte limit")

        blockers = set(report["link"]["blocking_capabilities"])
        if auth_info is None:
            blockers.add("codex-sign-in-missing")
        raw_config = snap.read(selected / "config.yaml")
        if raw_config is None and not {"SOUL.md", "AGENTS.md"}.intersection(docs):
            raise HomeError("selected Hermes profile has no configuration or identity")
        config = hermes._yaml(raw_config or b"{}", allow_aliases=True)
        approvals = config.get("approvals")
        security = config.get("security")
        if approvals == {"mode": "manual"} and security in (None, {}):
            blockers.discard("permissions")
        elif approvals not in (None, {}) or security not in (None, {}):
            blockers.add("permissions")
        if config.get("tools") not in (None, {}, []):
            blockers.add("tools")
        if config.get("delegation"):
            blockers.add("delegation")
        if any(
            config.get(key)
            for key in ("agent", "checkpoints", "compression", "curator",
                        "fallback_models", "toolsets", "disabled_toolsets")
        ):
            blockers.add("runtime-settings")
        manual_findings = {
            item["id"] for item in report["compatibility"]["findings"]
            if item["status"] == "manual_required"
        }
        blockers.update(manual_findings & {"fallback-model", "chat-routing"})
        if "unknown-configuration" in manual_findings:
            # An empty fallback list is routine in the Hermes source.
            known = {"agent", "approvals", "checkpoints", "compression", "curator",
                     "delegation", "display", "fallback_models", "mcp_servers",
                     "memory", "model", "security", "skills", "stt", "terminal", "tools", "tts"}
            if any(value and key not in known for key, value in config.items()):
                blockers.add("unknown-configuration")
        reviewed_denials = [hermes._absolute(item) for item in deny_read]
        denied = {source, codex_home, Path("/proc"), *reviewed_denials}
        native_denials = _native_denial_mounts(denied)
        protected = {source, workspace, codex_home}
        for path in reviewed_denials:
            snap.directory(path)
            if _overlap(snap, path, workspace):
                raise HomeError("denied path must be separate from the project")
            protected.add(path)
        mcp_outside_high_scope = mcp_config is not None and restriction == "high"
        if mcp_config and not mcp_outside_high_scope:
            mcp_config = hermes._absolute(mcp_config)
            snap.directory(mcp_config.parent)
            if _overlap(snap, mcp_config.parent, source) or _overlap(snap, mcp_config.parent, workspace):
                raise HomeError("native MCP policy must be outside the Hermes source and project")
            protected.add(mcp_config.parent)

        write_root = write_mount = None
        if additional_write_root is not None:
            write_root, write_mount = _approve_write_root(
                additional_write_root, snap, protected, ambient,
            )
        mcp = {}
        if mcp_outside_high_scope:
            blockers.add("mcp")
        elif mcp_config:
            configured = config.get("mcp_servers")
            if not isinstance(configured, dict):
                raise HomeError("explicit native MCP policy requires named Hermes MCP servers")
            for server in configured.values():
                if not isinstance(server, dict) or set(server) - {"command", "args", "env"}:
                    raise HomeError("source MCP has settings without a supported native translation")
            mcp = _mcp_policy(
                snap.read(mcp_config), set(configured), source, workspace, codex_home,
                write_root=write_root,
            )
            blockers.discard("mcp")
        context = "\n\n".join(
            docs[filename].decode()
            for filename in ("SOUL.md", "AGENTS.md", "USER.md", "MEMORY.md")
            if filename in docs
        )
        if len(context.encode()) > MAX_CONTEXT:
            blockers.add("identity-context-limit")
        # Allow large skill bodies. Bound only the published catalog, with a
        # conservative allowance for native labels and projected skill paths.
        catalog_bytes = sum(
            len(raw.split(b"\n---", 1)[0]) + 256
            for relative, (raw, _) in skills.items()
            if relative.name == "SKILL.md" and len(relative.parts) == 2
        )
        if catalog_bytes > MAX_SKILL_CATALOG_BYTES:
            blockers.add("skill-catalog-limit")
        if include_memory and report["link"]["curated_memory"] == "missing":
            blockers.add("curated-memory-missing")
        server_executable = None
        if app_server:
            _check_server_account(codex_home)
            executable = _codex_executable(workspace, denied, write_root)
            server_executable = (executable, _executable_identity(executable))
        snap.verify()
    except (OSError, UnicodeError):
        raise SelectionInspectionError(
            "cannot safely inspect the selected Hermes source, project, or private Codex policy"
        ) from None

    identity, digest = hermes._link_fingerprint(snap, selected, workspace)
    inputs = [digest, str(codex_home), snap.dirs[codex_home][0], auth_info, model, CODEX_VERSION,
              include_memory, proxy, sorted(map(str, denied))]
    if restriction != "medium":
        inputs.append(restriction)
    if write_root is not None:
        inputs.append((str(write_root), snap.dirs[write_root][0]))
    if app_server:
        executable, file_identity = server_executable
        inputs.append((APP_SERVER_MODE, str(executable), file_identity))
    review_id = hashlib.sha256(json.dumps(inputs).encode()).hexdigest()
    report["status"] = "native-launch-preview"
    report["link"].update(
        source_identity=identity,
        selection_digest=digest,
        account="explicit-private-native-codex-chatgpt-sign-in",
        model=model,
        reasoning_effort="native-default",
        codex_version=CODEX_VERSION,
        restriction=restriction,
        native_permission_profile=RESTRICTION_PROFILES[restriction],
        filesystem={
            "workspace": str(workspace),
            "workspace_access": "read" if restriction == "high" else "write",
            "additional_write_root": str(write_root) if write_root is not None else None,
            "deny_read": sorted(map(str, denied)),
            "shell_network": False,
        },
        project_instructions="native" if project_doc is not None else "absent",
        identity_delivery="adapted-private-config",
        skills_delivery="native-agent-skills",
        approvals="native-no-escalation",
        mcp=(
            "blocked-outside-read-only-project-scope" if mcp_outside_high_scope
            else "native-explicit-stdio-policy" if mcp else "absent-or-blocked"
        ),
        learning="disabled",
        delegation="disabled",
        execution="untested",
        blocking_capabilities=sorted(blockers),
        review_id=review_id,
    )
    if app_server:
        report["link"]["launch_mode"] = APP_SERVER_MODE
        report["link"]["codex_executable"] = str(server_executable[0])
    return report, (
        snap, workspace, codex_home, auth_info, context, skills, mcp, denied, proxy,
        restriction, write_root, write_mount, server_executable, native_denials,
    )


def _config(workspace, private_home, executable, model, context, mcp, denied, restriction, write_root):
    permission_profile = RESTRICTION_PROFILES[restriction]
    workspace_access = "read" if restriction == "high" else "write"
    lines = [
        "# Generated by Soulsteads for one approved Hermes launch.",
        f"developer_instructions = {_quote(context)}",
        f"model = {_quote(model)}",
        'model_provider = "openai"',
        'forced_login_method = "chatgpt"',
        'cli_auth_credentials_store = "file"',
        'approval_policy = "never"',
        f"default_permissions = {_quote(permission_profile)}",
        'web_search = "disabled"',
        "allow_login_shell = false",
        "[analytics]",
        "enabled = false",
        "[features]",
        "apps = false",
        "browser_use = false",
        "daemon_auto_start = false",
        "external_agent_memory_import = false",
        "hooks = false",
        "memories = false",
        "multi_agent_v2 = false",
        "plugins = false",
        "request_permissions_tool = false",
        "skill_mcp_dependency_install = false",
        "[agents]",
        "enabled = false",
        "[shell_environment_policy]",
        'inherit = "core"',
        "[skills]",
        "max_context_tokens = 10000",
        "[skills.bundled]",
        "enabled = false",
        f"[permissions.{permission_profile}.network]",
        "enabled = false",
        f"[permissions.{permission_profile}.filesystem]",
        '":minimal" = "read"',
        '"/usr" = "read"',
        f"{_quote(workspace)} = {_quote(workspace_access)}",
        f'{_quote(private_home / ".agents")} = "read"',
        f'{_quote(private_home / "tmp")} = "write"',
    ]
    if not executable.is_relative_to("/usr"):
        lines.append(f'{_quote(executable)} = "read"')
    if write_root is not None:
        lines.append(f'{_quote(write_root)} = "write"')
    lines.extend(f'{_quote(path)} = "deny"' for path in sorted(denied))
    for name, server in sorted(mcp.items()):
        table = f"mcp_servers.{_quote(name)}"
        lines.append(f"[{table}]")
        lines.append(f"command = {_quote(server['command'])}")
        lines.append("enabled_tools = [" + ", ".join(map(_quote, server["enabled_tools"])) + "]")
        if "args" in server:
            lines.append("args = [" + ", ".join(map(_quote, server["args"])) + "]")
        if "env" in server:
            lines.append(f"[{table}.env]")
            lines.extend(f"{_quote(key)} = {_quote(value)}" for key, value in sorted(server["env"].items()))
        for tool, policy in sorted(server["tools"].items()):
            lines.append(f"[{table}.tools.{_quote(tool)}]")
            lines.append(f"approval_mode = {_quote(policy['approval_mode'])}")
    config = "\n".join(lines) + "\n"
    try:
        rendered_mcp = tomllib.loads(config).get("mcp_servers", {})
    except tomllib.TOMLDecodeError:
        raise HomeError("could not render the reviewed Codex configuration") from None
    if rendered_mcp != mcp:
        raise HomeError("generated Codex MCP configuration differs from the reviewed policy")
    return config


class TerminalTermination(BaseException):
    def __init__(self, signum):
        self.status = 128 + signum


class LaunchCleanupError(HomeError):
    """A native launch did not release all of its private resources."""


def _terminate(signum, _frame):
    raise TerminalTermination(signum)


@contextmanager
def terminal_signals(*, session=False):
    def interrupt(_signum, _frame):
        # Preserve the one-shot SIGTERM status.
        raise KeyboardInterrupt()

    term = signal.getsignal(signal.SIGTERM)
    handler = _terminate if session or term is _terminate else interrupt
    with ExitStack() as restore:
        for signum, action in ((signal.SIGHUP, _terminate), (signal.SIGTERM, handler)):
            restore.callback(signal.signal, signum, signal.signal(signum, action))
        yield


@contextmanager
def _defer_interrupts():
    pending = []

    def defer(signum, _frame):
        if not pending:
            pending.append(signum)

    unwinding = sys.exception() is not None
    with ExitStack() as restore:
        for signum in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
            restore.callback(signal.signal, signum, signal.signal(signum, defer))
        yield
    if pending and not unwinding:
        signal.raise_signal(pending[0])


@contextmanager
def _launch_resources():
    resources = ExitStack()
    try:
        yield resources
    finally:
        with _defer_interrupts():
            try:
                resources.close()
            except OSError as exc:
                raise LaunchCleanupError("could not finish private Codex launch cleanup") from exc


def _signal_native_group(process, signum):
    with suppress(ProcessLookupError):
        os.killpg(process.pid, signum)


def _stop_native(process):
    if process.returncode is not None:
        return
    _signal_native_group(process, signal.SIGTERM)
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOWAIT | os.WNOHANG):
            break
        time.sleep(0.02)
    # Pin the leader until the last group signal. The numeric group could
    # belong to a different process once the leader is reaped.
    _signal_native_group(process, signal.SIGKILL)
    process.wait()


def _run(argv, *, cwd, env, stdin):
    with _launch_resources() as resources:
        with _defer_interrupts():
            process = resources.enter_context(
                subprocess.Popen(argv, cwd=cwd, env=env, stdin=stdin, start_new_session=True)
            )
            resources.callback(_stop_native, process)
        os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOWAIT)
        _signal_native_group(process, signal.SIGKILL)
        return process.wait()


def _remove_config(fd, staged):
    current = os.stat("config.toml", dir_fd=fd, follow_symlinks=False)
    if (
        not stat.S_ISREG(current.st_mode) or current.st_uid != os.getuid()
        or (current.st_dev, current.st_ino) != (staged.st_dev, staged.st_ino)
    ):
        raise LaunchCleanupError("private Codex config changed during launch; inspect before retrying")
    os.unlink("config.toml", dir_fd=fd)
    os.fsync(fd)


def _remove_projection(path, owned):
    current = path.lstat()
    if (
        not stat.S_ISDIR(current.st_mode) or current.st_uid != os.getuid()
        or (current.st_dev, current.st_ino) != (owned.st_dev, owned.st_ino)
        or path.resolve(strict=True) != path
    ):
        raise LaunchCleanupError("private Codex projection changed during launch; inspect before retrying")
    shutil.rmtree(path)


def _outside(path, chain, protected, snap):
    for root in protected:
        if path.is_relative_to(root):
            return False
        if root in snap.dirs and snap.dirs[root][1][:2] in (item[:2] for item in chain):
            return False
    return True


def launch(plan, token, *, prompt_file=None, task=None, json_events=False):
    """Launch approved resources without exposing any source text on the command line."""
    report, lease = plan
    findings = report["link"]
    if token != findings["review_id"]:
        raise HomeError("approved launch is stale; preview the current selection and approve again")
    if findings["blocking_capabilities"]:
        raise HomeError("required capabilities are blocked; review the launch before retrying")
    (
        snap, workspace, codex_home, auth_info, context, skills, mcp, denied, proxy,
        restriction, write_root, write_mount, server_executable, native_denials,
    ) = lease
    app_server = server_executable is not None
    if app_server and (prompt_file is not None or task is not None or json_events):
        raise HomeError("app-server mode uses native stdio and cannot take terminal or task options")
    if task is not None and (prompt_file is not None or len(task) > MAX_CONTEXT):
        raise HomeError("launch requires one task input of at most 1 MiB")
    prompt = task
    path = None
    if prompt_file is not None:
        path = hermes._absolute(prompt_file)
        parent_fd, parent_chain = hermes._open_dir(path.parent)
        os.close(parent_fd)
        if not _outside(path, parent_chain, denied, snap):
            raise HomeError("prompt file must be outside denied sources and the native account")
    if not sys.platform.startswith("linux"):
        raise HomeError("private linked launches require Linux native permissions")
    import fcntl

    if path is not None:
        prompt = snap.read(path)
        if prompt is None or len(prompt) > MAX_CONTEXT:
            raise HomeError("prompt file is missing or exceeds 1 MiB")

    executable = _codex_executable(workspace, denied, write_root)
    if app_server and (executable, _executable_identity(executable)) != server_executable:
        raise HomeError("approved Codex executable changed; preview the current selection and approve again")
    env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "CODEX_DISABLE_TELEMETRY": "1"}
    if proxy:
        env.update(HTTPS_PROXY=proxy, https_proxy=proxy)
    temp_root = NATIVE_TMP_ROOT
    temp_fd, temp_chain = hermes._open_dir(temp_root)
    os.close(temp_fd)
    if not _outside(temp_root, temp_chain, {workspace, *denied}, snap):
        raise HomeError("system temporary directory overlaps a reviewed or denied directory")

    fd, chain = hermes._open_dir(codex_home)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if snap.dirs[codex_home][0] != chain or _auth_identity(fd) != auth_info:
            raise HomeError("private Codex account or sign-in changed; preview again")
        if app_server:
            _check_server_account(codex_home)
        with terminal_signals(session=app_server), _launch_resources() as resources:
            with _defer_interrupts():
                private_home = Path(tempfile.mkdtemp(prefix=PROJECTION_PREFIX, dir=temp_root))
                resources.callback(_remove_projection, private_home, private_home.lstat())
            private_tmp = private_home / "tmp"
            private_tmp.mkdir(mode=0o700)
            probe_home = private_home / "version-check"
            probe_home.mkdir(mode=0o700)
            env.update(HOME=str(private_home), CODEX_HOME=str(probe_home), TMPDIR=str(private_tmp))
            try:
                result = subprocess.run(
                    [executable, "--version"], cwd=private_home, capture_output=True,
                    env=env, stdin=subprocess.DEVNULL, text=True, timeout=10,
                )
            except subprocess.TimeoutExpired:
                raise HomeError("Codex version check timed out") from None
            if result.returncode or result.stdout.strip() != f"codex-cli {CODEX_VERSION}":
                raise HomeError(f"private linked launches require qualified Codex CLI {CODEX_VERSION}")
            for relative, (raw, mode) in skills.items():
                target = private_home / ".agents" / "skills" / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(descriptor, "wb") as resource:
                    resource.write(raw)
                    os.fchmod(resource.fileno(), mode)
            env.update(
                CODEX_HOME=str(codex_home),
                PWD=str(workspace),
            )
            config = _config(
                workspace, private_home, executable, findings["model"], context, mcp, native_denials,
                restriction, write_root,
            )
            snap.verify()
            with _defer_interrupts():
                publish_file(
                    fd, "config.toml", config,
                    on_published=lambda staged: resources.callback(_remove_config, fd, staged),
                )
            if write_root is not None:
                _check_write_inventory(write_root, write_mount)
            # Verify the project and source again after the short publication window.
            snap.absent.remove(codex_home / "config.toml")
            snap.dirs.pop(codex_home)
            snap.verify()
            rebound, current_chain = hermes._open_dir(codex_home)
            try:
                if current_chain != chain or _auth_identity(rebound) != auth_info:
                    raise HomeError("private Codex account changed before launch")
            finally:
                os.close(rebound)
            if app_server:
                _check_server_account(codex_home)
                if _executable_identity(executable) != server_executable[1]:
                    raise HomeError("approved Codex executable changed before launch")
                status = _run(
                    [executable, "app-server", "--strict-config", "--listen", "stdio://"],
                    cwd=workspace, env=env, stdin=None,
                )
                return 128 - status if status < 0 else status

            arguments = [
                executable, "exec", "--strict-config", "--ignore-rules", "--skip-git-repo-check",
                "--no-subagents", "--ephemeral",
            ]
            if json_events:
                arguments.append("--json")
            arguments.append("-")
            with tempfile.TemporaryFile(dir=private_tmp) as input_file:
                if prompt is not None:
                    input_file.write(prompt)
                    input_file.seek(0)
                return _run(arguments, cwd=workspace, env=env, stdin=input_file if prompt is not None else None)
    except (FileNotFoundError, PermissionError, BlockingIOError):
        raise HomeError("private Codex launch inputs disappeared, became inaccessible, or are in use") from None
    finally:
        os.close(fd)
