"""Explicit local Hermes imports; no source execution or live ownership transfer."""

from __future__ import annotations

import ctypes
import errno
import hashlib
import json
import os
import re
import secrets
import shutil
import stat
import sys
from pathlib import Path
from typing import NoReturn

from . import core, mounts
from .paths import agents_dir

MAX_FILE = 2 * 1024 * 1024
MAX_TOTAL = 64 * 1024 * 1024
MAX_ENTRIES = 10000
MAX_YAML_EVENTS = 20000
MAX_YAML_DEPTH = 40
MAX_YAML_LOGICAL_NODES = 100000
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")


class ImportErrorSafe(core.HomeError):
    """An importer error that never includes source content or parser excerpts."""


def require_yaml():
    try:
        import yaml
    except ImportError:
        raise ImportErrorSafe(
            "Hermes import requires PyYAML; install 'soulsteads[hermes]'"
        ) from None
    return yaml


def _validate_config_aliases(yaml, root):
    """Validate YAML aliases as a bounded logical tree before construction."""
    if root is None:
        return
    safe_tags = set(yaml.SafeLoader.yaml_constructors) - {None}
    map_tag = yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG
    seq_tag = yaml.resolver.BaseResolver.DEFAULT_SEQUENCE_TAG
    str_tag = "tag:yaml.org,2002:str"
    merge_tag = "tag:yaml.org,2002:merge"
    logical_nodes = 0

    def fail(message) -> NoReturn:
        raise ImportErrorSafe(message)

    def merge_sources(node):
        if isinstance(node, yaml.nodes.MappingNode) and node.tag == map_tag:
            return [node]
        if isinstance(node, yaml.nodes.SequenceNode):
            if node.tag != seq_tag:
                fail("YAML merge requires a standard sequence tag")
            if not all(
                isinstance(item, yaml.nodes.MappingNode) and item.tag == map_tag
                for item in node.value
            ):
                fail("YAML merge source must be a mapping")
            return list(node.value)
        fail("YAML merge source must be a mapping")

    def visit(node, depth, active):
        nonlocal logical_nodes
        logical_nodes += 1
        if logical_nodes > MAX_YAML_LOGICAL_NODES:
            fail("YAML alias expansion exceeds import limit")
        if depth > MAX_YAML_DEPTH:
            fail("YAML nesting exceeds import limit")
        if id(node) in active:
            fail("recursive YAML aliases are not supported")
        if node.tag not in safe_tags:
            fail("unsupported YAML tag")
        if isinstance(node, yaml.nodes.ScalarNode):
            return None

        active.add(id(node))
        try:
            if isinstance(node, yaml.nodes.SequenceNode):
                for item in node.value:
                    visit(item, depth + 1, active)
                return None
            if not isinstance(node, yaml.nodes.MappingNode):
                fail("invalid YAML node")
            if node.tag != map_tag:
                for key_node, value_node in node.value:
                    visit(key_node, depth + 1, active)
                    visit(value_node, depth + 1, active)
                return None

            explicit, merged = set(), set()
            has_merge = False
            for key_node, value_node in node.value:
                if key_node.tag == merge_tag:
                    if has_merge:
                        fail("duplicate YAML merge key")
                    has_merge = True
                    for source in merge_sources(value_node):
                        source_keys = visit(source, depth + 1, active)
                        if merged.intersection(source_keys):
                            fail("ambiguous YAML merge keys")
                        merged.update(source_keys)
                    continue
                if (
                    not isinstance(key_node, yaml.nodes.ScalarNode)
                    or key_node.tag != str_tag
                ):
                    fail("invalid or duplicate YAML mapping key")
                visit(key_node, depth + 1, active)
                if key_node.value in explicit:
                    fail("invalid or duplicate YAML mapping key")
                explicit.add(key_node.value)
                visit(value_node, depth + 1, active)
            return merged | explicit
        finally:
            active.remove(id(node))

    visit(root, 1, set())


def _yaml(raw, *, allow_aliases=False):
    yaml = require_yaml()

    if len(raw) > MAX_FILE:
        raise ImportErrorSafe("YAML input exceeds import limit")

    class StrictLoader(yaml.SafeLoader):
        pass

    def mapping(loader, node):
        result = {}
        explicit, merges, entries = set(), [], []
        for key_node, value_node in node.value:
            if key_node.tag == "tag:yaml.org,2002:merge":
                if not allow_aliases:
                    raise ImportErrorSafe("YAML aliases or excessive nodes are not supported")
                if isinstance(value_node, yaml.nodes.MappingNode):
                    merges.append([value_node])
                elif isinstance(value_node, yaml.nodes.SequenceNode):
                    merges.append(value_node.value)
                else:
                    raise ImportErrorSafe("YAML merge source must be a mapping")
                continue
            key = loader.construct_object(key_node)
            if not isinstance(key, str) or key in explicit:
                raise ImportErrorSafe("invalid or duplicate YAML mapping key")
            explicit.add(key)
            entries.append((key, value_node))
        for sources in merges:
            for source in sources:
                merged = loader.construct_object(source)
                if not isinstance(merged, dict):
                    raise ImportErrorSafe("YAML merge source must be a mapping")
                for key, value in merged.items():
                    if not isinstance(key, str) or key in result:
                        raise ImportErrorSafe("ambiguous YAML merge keys")
                    result[key] = value
        for key, value_node in entries:
            result[key] = loader.construct_object(value_node)
        return result

    StrictLoader.add_constructor(
        yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, mapping
    )
    try:
        depth = 0
        for count, event in enumerate(yaml.parse(raw), 1):
            if count > MAX_YAML_EVENTS or (
                isinstance(event, yaml.events.AliasEvent) and not allow_aliases
            ):
                raise ImportErrorSafe(
                    "YAML aliases or excessive nodes are not supported"
                )
            if isinstance(
                event, (yaml.events.MappingStartEvent, yaml.events.SequenceStartEvent)
            ):
                depth += 1
            elif isinstance(
                event, (yaml.events.MappingEndEvent, yaml.events.SequenceEndEvent)
            ):
                depth -= 1
            if depth > MAX_YAML_DEPTH:
                raise ImportErrorSafe("YAML nesting exceeds import limit")
        if allow_aliases:
            _validate_config_aliases(
                yaml, yaml.compose(raw, Loader=yaml.SafeLoader)
            )
        value = yaml.load(raw, Loader=StrictLoader)
        if value is None:
            value = {}
        if not isinstance(value, dict):
            raise ImportErrorSafe("YAML must be a mapping")
        return value
    except (yaml.YAMLError, UnicodeError, ValueError, TypeError, RecursionError):
        raise ImportErrorSafe("invalid YAML; source details suppressed") from None


def _identity(info):
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_uid,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _absolute(path):
    path = Path(path).expanduser()
    if ".." in path.parts:
        raise ImportErrorSafe("parent traversal is not allowed")
    return path.absolute()


def _open_dir(path):
    """Walk all lexical ancestors without following directory links."""
    path = _absolute(path)
    fd = os.open(path.anchor, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    chain = []
    try:
        for part in path.parts[1:]:
            new = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = new
            info = os.fstat(fd)
            sticky = info.st_uid == 0 and info.st_mode & stat.S_ISVTX
            if info.st_uid not in (0, os.getuid()) or (
                info.st_mode & 0o022 and not sticky
            ):
                raise ImportErrorSafe(
                    "unsafe source or destination directory permissions"
                )
            chain.append((info.st_dev, info.st_ino, info.st_mode, info.st_uid))
        return fd, chain
    except BaseException:
        os.close(fd)
        raise


class Snapshot:
    """Bounded source bytes plus file, absence, and ancestor identity checks."""

    def __init__(self):
        self.files = {}
        self.dirs = {}
        self.absent = set()
        self.total = 0

    def directory(self, path):
        path = _absolute(path)
        fd, chain = _open_dir(path)
        try:
            record = (chain, _identity(os.fstat(fd)))
            if self.dirs.setdefault(path, record) != record:
                raise ImportErrorSafe("source directory changed")
        finally:
            os.close(fd)

    def entry_present(self, path):
        """Detect an immediate configuration entry without opening or following it."""
        path = _absolute(path)
        parent = path.parent
        self.directory(parent.parent)
        try:
            fd, chain = _open_dir(parent)
        except FileNotFoundError:
            self.absent.add(parent)
            return False
        try:
            record = (chain, _identity(os.fstat(fd)))
            if self.dirs.setdefault(parent, record) != record:
                raise ImportErrorSafe("source directory changed")
            try:
                os.stat(path.name, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                self.absent.add(path)
                return False
            return True
        finally:
            os.close(fd)

    def read(self, path):
        path = _absolute(path)
        if path in self.files:
            return self.files[path][0]
        # Record every absent optional path without following any existing ancestor.
        ancestor = path.parent
        missing = []
        while True:
            try:
                fd, _ = _open_dir(ancestor)
                os.close(fd)
                self.directory(ancestor)
                break
            except FileNotFoundError:
                missing.append(ancestor)
                ancestor = ancestor.parent
        if missing:
            self.absent.add(missing[-1])
            return None
        fd, _ = _open_dir(path.parent)
        try:
            try:
                before = os.stat(path.name, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                self.absent.add(path)
                return None
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_uid != os.getuid()
                or before.st_nlink != 1
                or before.st_size > MAX_FILE
            ):
                raise ImportErrorSafe(
                    "unsafe source file type, ownership, links or size"
                )
            child = os.open(
                path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd
            )
            try:
                if _identity(os.fstat(child)) != _identity(before):
                    raise ImportErrorSafe("source changed during read")
                data = bytearray()
                while len(data) <= MAX_FILE:
                    chunk = os.read(child, min(65536, MAX_FILE + 1 - len(data)))
                    if not chunk:
                        break
                    data.extend(chunk)
                if (
                    len(data) != before.st_size
                    or _identity(os.fstat(child)) != _identity(before)
                    or _identity(os.stat(path.name, dir_fd=fd, follow_symlinks=False))
                    != _identity(before)
                ):
                    raise ImportErrorSafe("source changed during read")
            finally:
                os.close(child)
        finally:
            os.close(fd)
        self.total += len(data)
        if self.total > MAX_TOTAL or len(self.files) >= MAX_ENTRIES:
            raise ImportErrorSafe("aggregate import limit exceeded")
        self.files[path] = (bytes(data), _identity(before))
        return bytes(data)

    def verify(self):
        for path, (chain, info) in self.dirs.items():
            fd, current = _open_dir(path)
            try:
                if chain != current or _identity(os.fstat(fd)) != info:
                    raise ImportErrorSafe(
                        "source directory binding or inventory changed"
                    )
            finally:
                os.close(fd)
        for path in self.absent:
            fd, _ = _open_dir(path.parent)
            try:
                try:
                    os.stat(path.name, dir_fd=fd, follow_symlinks=False)
                except FileNotFoundError:
                    continue
                raise ImportErrorSafe("source appeared during import")
            finally:
                os.close(fd)
        for path, (_, expected) in self.files.items():
            fd, _ = _open_dir(path.parent)
            try:
                if (
                    _identity(os.stat(path.name, dir_fd=fd, follow_symlinks=False))
                    != expected
                ):
                    raise ImportErrorSafe("source file changed during import")
            finally:
                os.close(fd)


def _names(value):
    if value is None:
        return set()
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ImportErrorSafe("invalid disabled-skills list")
    return {item.strip() for item in value if item.strip()}


def _skills(selected, config, snap, platform, unsupported, *, names=None):
    settings = config.get("skills") or {}
    if not isinstance(settings, dict):
        raise ImportErrorSafe("skills settings must be a mapping")
    overrides = settings.get("platform_disabled") or {}
    if not isinstance(overrides, dict):
        raise ImportErrorSafe("platform skill settings must be a mapping")
    disabled = _names(settings.get("disabled")) | _names(overrides.get(platform))
    disabled.discard("hermes-agent")
    for key in settings:
        if key not in {"disabled", "platform_disabled"} and settings[key]:
            unsupported.append(
                "additional Hermes skill discovery/settings require manual review"
            )
    root = selected / "skills"
    # An absent catalogue is recorded so a late tree cannot silently change selection.
    try:
        snap.directory(root)
    except FileNotFoundError:
        snap.read(root / "SKILL.md")
        return {}
    pending, paths, count = [root], [], 0
    excluded = {
        ".git",
        ".archive",
        "archive",
        "__pycache__",
        "node_modules",
        ".venv",
        "venv",
    }
    while pending:
        directory = pending.pop()
        snap.directory(directory)
        fd, _ = _open_dir(directory)
        try:
            for name in sorted(os.listdir(fd)):
                count += 1
                if count > MAX_ENTRIES:
                    raise ImportErrorSafe("skill inventory exceeds import limit")
                if name in excluded or core._nonportable_skill_entry(name):
                    continue
                if name == "_org":
                    unsupported.append(
                        "organization skill discovery requires manual review"
                    )
                    continue
                info = os.stat(name, dir_fd=fd, follow_symlinks=False)
                item = directory / name
                if stat.S_ISDIR(info.st_mode):
                    pending.append(item)
                elif stat.S_ISREG(info.st_mode):
                    paths.append(item)
                else:
                    raise ImportErrorSafe("skill tree contains links or special files")
        finally:
            os.close(fd)
    owners, enabled = {}, {}
    support = {"references", "assets", "templates", "scripts"}
    import sys

    for path in sorted(paths):
        if path.name != "SKILL.md" or any(
            part in support for part in path.relative_to(root).parts[:-1]
        ):
            continue
        raw = snap.read(path)
        match = re.match(
            rb"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|$)", raw, re.DOTALL
        )
        if not match:
            raise ImportErrorSafe("skill requires YAML frontmatter")
        metadata = _yaml(match.group(1))
        name = metadata.get("name")
        description = metadata.get("description")
        if (
            not isinstance(name, str)
            or not SLUG.fullmatch(name)
            or not isinstance(description, str)
            or not description.strip()
        ):
            raise ImportErrorSafe("skill requires a slug name and nonempty description")
        if name in owners.values():
            raise ImportErrorSafe("duplicate canonical skill name")
        owners[path.parent] = name
        platforms = metadata.get("platforms") or []
        if isinstance(platforms, str):
            platforms = [platforms]
        if not isinstance(platforms, list) or any(
            not isinstance(x, str) for x in platforms
        ):
            raise ImportErrorSafe("invalid skill platform metadata")
        aliases = {"macos": "darwin", "windows": "win32"}
        host_match = not platforms or any(
            sys.platform.startswith(aliases.get(x.lower(), x.lower()))
            for x in platforms
        )
        if metadata.get("environments"):
            unsupported.append("environment-conditioned skills require manual review")
            continue
        if name not in disabled and host_match and (names is None or name in names):
            enabled[name] = path.parent
    result = {}
    for path in sorted(paths):
        candidates = [owner for owner in owners if path.is_relative_to(owner)]
        if not candidates:
            continue
        owner = max(candidates, key=lambda item: len(item.parts))
        name = owners[owner]
        if enabled.get(name) != owner:
            continue
        relative = path.relative_to(owner)
        if any(part.startswith(".git") for part in relative.parts):
            raise ImportErrorSafe("selected skill contains forbidden Git metadata paths")
        raw = snap.read(path)
        if relative == Path("SKILL.md"):
            from .skill_conversion import convert_skill

            try:
                raw = convert_skill(raw, name)
            except ValueError:
                raise ImportErrorSafe(
                    "skill cannot be converted to portable Agent Skills metadata"
                ) from None
        result[Path(name) / relative] = (
            raw,
            0o700 if snap.files[_absolute(path)][1][2] & 0o111 else 0o600,
        )
    return result


def _disabled_context_documents(config):
    memory = config.get("memory", {})
    if not isinstance(memory, dict):
        raise ImportErrorSafe("Hermes memory settings must be a mapping")
    disabled = set()
    for key, filename in (
        ("user_profile_enabled", "USER.md"),
        ("memory_enabled", "MEMORY.md"),
    ):
        value = memory.get(key, True)
        if type(value) in (int, bool):
            value = str(int(value))
        elif isinstance(value, str):
            value = value.strip().lower()
        else:
            value = None
        if value in ("0", "false", "no", "off"):
            disabled.add(filename)
        elif value not in ("1", "true", "yes", "on"):
            raise ImportErrorSafe(f"Hermes memory.{key} must be a boolean setting")
    return disabled


def _profile_path(source, profile):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", profile or ""):
        raise ImportErrorSafe("profile must be a valid Hermes profile identifier")
    return source if profile == "default" else source / "profiles" / profile


def _profile_documents(snap, selected, workspace, filenames, disabled):
    documents = {}
    for filename in filenames:
        if filename in disabled:
            continue
        raw = snap.read(selected / filename)
        if raw is None and workspace is not None and filename != "MEMORY.md":
            raw = snap.read(workspace / filename)
        if filename in ("USER.md", "MEMORY.md"):
            memory = snap.read(selected / "memories" / filename)
            if memory is not None:
                raw = memory
        if raw is not None:
            raw.decode("utf-8")
            documents[filename] = raw
    return documents


def _check_link_workspace(snap, source, workspace):
    if source.is_relative_to(workspace) or workspace.is_relative_to(source):
        raise ImportErrorSafe("link workspace must be separate from the Hermes source")
    snap.directory(source)
    source_chain, source_info = snap.dirs[source]
    workspace_chain, workspace_info = snap.dirs[workspace]
    if (
        source_info[:2] in (entry[:2] for entry in workspace_chain)
        or workspace_info[:2] in (entry[:2] for entry in source_chain)
    ):
        raise ImportErrorSafe("link workspace must be separate from the Hermes source")


def _link_has_terminal_requirements(terminal):
    if terminal is None:
        return False
    if not isinstance(terminal, dict):
        return True
    # Hermes names the ordinary host backend `local` and accepts `env_type`
    # as its legacy alias. Its cwd placeholders select the launch directory.
    defaults = {
        "backend": (None, "local"),
        "env_type": (None, "local"),
        "cwd": (None, ".", "auto", "cwd"),
    }
    return any(value not in defaults.get(key, ()) for key, value in terminal.items())


def _link_fingerprint(snap, selected, workspace):
    def encode(value):
        return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()

    identity = (str(selected), snap.dirs[selected][0])
    selection = (
        identity,
        (str(workspace), snap.dirs[workspace][0]),
        [(str(path), info) for path, (_, info) in sorted(snap.files.items())],
        sorted(map(str, snap.absent)),
    )
    return encode(identity), encode(selection)


def _plan(
    name,
    source,
    profile,
    runtime,
    *,
    workspace=None,
    platform="cli",
    include_secrets=False,
    preview_link=False,
    link_memory=False,
    link_workspace_fallback=True,
    portable_only=False,
):
    from .runtimes import RUNTIMES

    if not SLUG.fullmatch(name or ""):
        raise ImportErrorSafe("name must be a lowercase hyphenated slug")
    source = _absolute(source)
    selected = _profile_path(source, profile)
    if runtime not in RUNTIMES or not SLUG.fullmatch(platform or ""):
        raise ImportErrorSafe("unsupported runtime or platform name")
    if preview_link and (runtime != "codex" or platform != "cli" or workspace is None):
        raise ImportErrorSafe("link preview requires Codex, the cli platform, and an explicit workspace")
    if preview_link and include_secrets:
        raise ImportErrorSafe("link preview cannot include secrets")
    require_yaml()
    snap = Snapshot()
    snap.directory(selected)
    workspace = _absolute(workspace) if workspace is not None else None
    if workspace:
        snap.directory(workspace)
        if preview_link:
            _check_link_workspace(snap, source, workspace)
    config_raw = snap.read(selected / "config.yaml")
    config = _yaml(config_raw or b"{}", allow_aliases=True)
    disabled_context = _disabled_context_documents(config)
    filenames = ("SOUL.md", "AGENTS.md", "USER.md")
    if not preview_link or link_memory:
        filenames += ("MEMORY.md",)
    documents = _profile_documents(
        snap, selected, workspace if link_workspace_fallback else None, filenames,
        disabled_context,
    )
    private = {}
    if "AGENTS.md" in documents:
        private["AGENTS.md"] = documents["AGENTS.md"]
    if config_raw is not None:
        private["config.yaml"] = config_raw
    if include_secrets:
        raw = snap.read(selected / ".env")
        if raw is not None:
            private[".env"] = raw
    unsupported = []
    hindsight_path = selected / "hindsight" / "config.json"
    if preview_link:
        hindsight_configured = snap.entry_present(hindsight_path)
        hindsight_raw = None
    else:
        hindsight_raw = snap.read(hindsight_path)
        hindsight_configured = hindsight_raw is not None
    memory = config.get("memory")
    hindsight_detected = hindsight_configured or (
        isinstance(memory, dict) and memory.get("provider") == "hindsight"
    )
    if hindsight_raw is not None:
        try:
            json.loads(hindsight_raw)
        except (ValueError, RecursionError):
            raise ImportErrorSafe(
                "invalid Hindsight JSON; source details suppressed"
            ) from None
        _yaml(hindsight_raw)  # Also reject duplicate keys and excessive structure.
        private["hindsight/config.json"] = hindsight_raw
    if hindsight_detected:
        unsupported.append(
            "Hindsight configuration detected; native integration choice is required before automatic setup"
        )
    pre_skill_gaps = len(unsupported)
    skills = _skills(selected, config, snap, platform, unsupported)
    skill_gaps = len(unsupported) > pre_skill_gaps
    from .compatibility import report as compatibility_report

    compatibility, manual = compatibility_report(
        documents=documents,
        skills=skills,
        config=config,
        hindsight_detected=hindsight_detected,
        preview_link=preview_link,
    )
    if manual:
        unsupported.append("Hermes configuration requires manual review")
    report = {
        "name": name,
        "profile": profile,
        "runtime": runtime,
        "platform": platform,
        "files": sorted(documents),
        "skills": sorted({item.parts[0] for item in skills}),
        "unsupported": sorted(set(unsupported)),
        "private_files": sorted(private),
        "hindsight": {
            "status": "configuration-detected" if hindsight_detected else "not-detected"
        },
        "compatibility": compatibility,
        "activation_ready": False,
        "status": "inspected",
    }
    if portable_only:
        report["omitted_native_references"] = sorted(name for name in private if name != "AGENTS.md")
        report["private_files"] = []
        private.clear()
    if preview_link:
        source_identity, selection_digest = _link_fingerprint(snap, selected, workspace)
        blocking = set(manual) & {"mcp", "tools", "permissions", "external-memory"}
        if skill_gaps:
            blocking.add("skills")
        if _link_has_terminal_requirements(config.get("terminal")):
            blocking.add("terminal")
        report["status"] = "link-preview"
        report["link"] = {
            "workspace": "explicit-directory",
            "source_identity": source_identity,
            "selection_digest": selection_digest,
            "identity": "selected" if "SOUL.md" in documents else "missing",
            "instructions": "selected" if "AGENTS.md" in documents else "missing",
            "user_profile": (
                "disabled" if "USER.md" in disabled_context
                else "selected" if "USER.md" in documents else "missing"
            ),
            "curated_memory": (
                "disabled" if "MEMORY.md" in disabled_context else
                "excluded" if not link_memory else
                "selected" if "MEMORY.md" in documents else "missing"
            ),
            "account": "native-codex-authentication-required",
            "model": "native-codex-selection-required",
            "blocking_capabilities": sorted(blocking),
        }
    snap.verify()
    return snap, selected, workspace, documents, skills, private, report


def inspect_source(name, source, profile=None, runtime="opencode", **options):
    if options.get("preview_link") and options.get("link_memory"):
        raise ImportErrorSafe("link preview cannot include curated memory")
    if profile is None:
        if options.get("preview_link"):
            raise ImportErrorSafe("link preview requires an explicit profile")
        profile = "default"
    try:
        return _plan(name, source, profile, runtime, **options)[-1]
    except (OSError, UnicodeError):
        raise ImportErrorSafe(
            "cannot safely inspect Hermes source; details suppressed"
        ) from None


def _open_destination_ancestor(path):
    missing = []
    current = path
    while not current.exists() and not current.is_symlink():
        missing.append(current)
        current = current.parent
    fd, chain = _open_dir(current)
    return fd, (chain, tuple(reversed(missing)))


def _check_destination_placement(target, ancestor, fd, chain, protected):
    """Reject overlap through a mount alias without listing protected directories."""
    inventory = mounts.mounts() if sys.platform == "linux" else None
    if inventory is not None:
        if Path(os.readlink(f"/proc/self/fd/{fd}")) != ancestor:
            raise ImportErrorSafe("destination directory changed while checking placement")
        _, device, physical = mounts.mounted_fd(fd, ancestor, inventory)
        physical /= target.relative_to(ancestor)
    ancestors = {entry[:2] for entry in chain}
    for root in protected:
        source_fd, _ = _open_dir(root)
        try:
            source_info = os.fstat(source_fd)
            overlaps = (source_info.st_dev, source_info.st_ino) in ancestors
            if inventory is not None:
                if Path(os.readlink(f"/proc/self/fd/{source_fd}")) != root:
                    raise ImportErrorSafe("source directory changed while checking placement")
                _, source_device, source_physical = mounts.mounted_fd(source_fd, root, inventory)
                source_locations = [(source_device, source_physical)]
                source_locations.extend(
                    (nested_device, nested_root)
                    for nested_device, nested_root, point in inventory.values()
                    if point != root and point.is_relative_to(root)
                )
                overlaps = overlaps or any(
                    device == protected_device and mounts.paths_overlap(physical, protected_path)
                    for protected_device, protected_path in source_locations
                )
        finally:
            os.close(source_fd)
        if overlaps:
            raise ImportErrorSafe(
                "source and destination must not overlap; choose a separate destination"
            )


def _inspect_import_parent(target, protected):
    fd, parent = _open_destination_ancestor(target.parent)
    try:
        chain, missing = parent
        ancestor = missing[0].parent if missing else target.parent
        _check_destination_placement(target, ancestor, fd, chain, protected)
        core._check_not_nested_git(target.parent)
        return parent
    finally:
        os.close(fd)


def _mkdir_parent(target, expected_parent, protected):
    path = target.parent
    fd, actual = _open_destination_ancestor(path)
    try:
        if expected_parent != actual:
            raise ImportErrorSafe("import destination changed; run a fresh --review")
        chain, missing = actual
        ancestor = missing[0].parent if missing else path
        _check_destination_placement(target, ancestor, fd, chain, protected)
        for directory in missing:
            os.mkdir(directory.name, mode=0o700, dir_fd=fd)
            new = os.open(
                directory.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd
            )
            os.close(fd)
            fd = new
        fresh, current = _open_dir(path)
        try:
            if current[:len(chain)] != chain or not os.path.samestat(os.fstat(fresh), os.fstat(fd)):
                raise ImportErrorSafe("destination parent changed")
            _check_destination_placement(target, path, fresh, current, protected)
            return fresh, current
        except BaseException:
            os.close(fresh)
            raise
    finally:
        os.close(fd)


def _import_target(name, path, base, source, selected, workspace):
    target = _absolute(
        path
        if path is not None
        else (Path(base) if base is not None else agents_dir()) / name
    )
    protected = tuple(dict.fromkeys(root for root in (_absolute(source), selected, workspace) if root))
    for root in protected:
        if mounts.paths_overlap(target, root):
            raise ImportErrorSafe("source and destination must not overlap")
    if target.exists() or target.is_symlink():
        raise ImportErrorSafe("destination already exists")
    return target, protected


def _review_import_plan(snap, report, source, workspace, target, parent, *, allow_partial):
    chain, missing = parent
    data = {
        "kind": "hermes-import-v1",
        "source": str(_absolute(source)),
        "workspace": str(workspace) if workspace is not None else None,
        "destination": str(target),
        "destination_ancestor": chain,
        "missing_parents": list(map(str, missing)),
        "allow_partial": allow_partial,
        "report": report,
        "directories": [(str(path), binding) for path, (binding, _) in sorted(snap.dirs.items())],
        "files": [
            (str(path), identity, hashlib.sha256(raw).hexdigest())
            for path, (raw, identity) in sorted(snap.files.items())
        ],
        "absent": sorted(map(str, snap.absent)),
    }
    plan_id = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    return plan_id


def review_import(
    name, source, profile="default", runtime="opencode", *, path=None, base=None,
    allow_partial=False, include_secrets=False, workspace=None, platform="cli",
):
    """Inspect the exact Hermes import and its destination without creating it."""
    if include_secrets:
        raise ImportErrorSafe("reviewed Hermes import requires omitting --include-secrets")
    try:
        snap, selected, workspace, _, skills, _, report = _plan(
            name, source, profile, runtime, workspace=workspace, platform=platform,
            portable_only=True,
        )
        target, protected = _import_target(name, path, base, source, selected, workspace)
        parent = _inspect_import_parent(target, protected)
        plan_id = _review_import_plan(
            snap, report, source, workspace, target, parent, allow_partial=allow_partial,
        )
        snap.verify()
        return {
            **report, "plan_id": plan_id, "destination": str(target),
            "allow_partial": allow_partial,
            "skill_files": sorted(map(str, skills)),
            "next_steps": {
                "review": "Inspect the selected documents and skill assets. Known runtime and credential paths stay at the source.",
                "reconnect": "Select the native provider and reconnect approved authentication, MCP and memory as needed.",
                "retest": "Run soulsteads verify on the destination, then start one fresh native task and check its result.",
                "reverse": "Select the original Hermes link to return to it. Use soulsteads revert to restore an earlier tracked Home revision.",
            },
        }
    except (OSError, UnicodeError):
        raise ImportErrorSafe("cannot safely review Hermes import; details suppressed") from None


def _publish(stage_fd, parent_fd, destination):
    """No-replace directory publication. Never fall back to overwrite-capable rename."""
    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform == "darwin":
        rename = getattr(libc, "renameatx_np", None)
        flags = 0x00000004  # RENAME_EXCL
    else:
        rename = getattr(libc, "renameat2", None)
        flags = 1  # RENAME_NOREPLACE
    if rename is None:
        raise ImportErrorSafe(
            "atomic no-replace import publication requires Linux renameat2 or macOS renameatx_np"
        )
    rename.argtypes = [
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_uint,
    ]
    rename.restype = ctypes.c_int
    if rename(stage_fd, b"home", parent_fd, os.fsencode(destination), flags):
        code = ctypes.get_errno()
        if code == errno.EEXIST:
            raise ImportErrorSafe("destination already exists; nothing was overwritten")
        raise ImportErrorSafe(
            "atomic import publication failed; nothing was overwritten"
        )


def import_profile(
    name,
    source,
    profile="default",
    runtime="opencode",
    *,
    path=None,
    base=None,
    allow_partial=False,
    include_secrets=False,
    reviewed_plan=None,
    **options,
):
    if options.get("preview_link"):
        raise ImportErrorSafe("link preview is only available through offline inspection")
    if reviewed_plan is not None and include_secrets:
        raise ImportErrorSafe("reviewed Hermes import requires omitting --include-secrets")
    return _apply_import(
        name, runtime, "hermes",
        lambda: _plan(
            name, source, profile, runtime, include_secrets=include_secrets,
            portable_only=reviewed_plan is not None, **options,
        ),
        path=path, base=base, allow_partial=allow_partial, source_root=source,
        reviewed_plan=reviewed_plan,
    )


def _portable_document_text(filename, raw):
    content = raw.decode("utf-8")
    if filename == "AGENTS.md":
        return (
            "# Imported Home instructions\n\nAt session start, read SOUL.md, USER.md, and MEMORY.md in this home.\n\n"
            "---\n\n" + content
        )
    return content


def _check_import_stage(target, stage_path, stage_fd, parent_fd, chain, protected):
    fresh, current = _open_dir(target.parent)
    try:
        if chain != current or not os.path.samestat(os.fstat(fresh), os.fstat(parent_fd)):
            raise ImportErrorSafe("destination parent changed")
        _check_destination_placement(target, target.parent, fresh, current, protected)
    finally:
        os.close(fresh)
    fresh, _ = _open_dir(stage_path)
    try:
        if not os.path.samestat(os.fstat(fresh), os.fstat(stage_fd)):
            raise ImportErrorSafe("import staging directory changed")
        if sys.platform == "linux" and (
            mounts.mount_id(fresh) != mounts.mount_id(parent_fd)
            or _stage_has_mounts(fresh)
        ):
            raise ImportErrorSafe("import staging directory contains a mount")
    finally:
        os.close(fresh)


def _stage_has_mounts(stage_fd):
    location = Path(os.readlink(f"/proc/self/fd/{stage_fd}"))
    return any(point.is_relative_to(location) for _, _, point in mounts.mounts().values())


def _apply_import(
    name, runtime, kind, plan, *, path, base, allow_partial, source_root,
    reviewed_plan=None,
):
    """Publish a new Home from an admitted local importer plan."""
    source_label = {"hermes": "Hermes", "openclaw": "OpenClaw"}[kind]
    stage = None
    stage_fd = None
    parent_fd = None
    published = False
    stage_identity = None
    try:
        snap, selected, workspace, documents, skills, private, report = plan()
        if report["unsupported"] and not allow_partial:
            raise ImportErrorSafe(
                "manual configuration required; inspect first, then acknowledge with --allow-partial"
            )
        target, protected = _import_target(name, path, base, source_root, selected, workspace)
        parent = _inspect_import_parent(target, protected)
        if reviewed_plan is not None:
            plan_id = _review_import_plan(
                snap, report, source_root, workspace, target, parent, allow_partial=allow_partial,
            )
            if plan_id != reviewed_plan:
                raise ImportErrorSafe("import plan does not match; run a fresh --review")
            snap.verify()
            report["plan_id"] = plan_id
        parent_fd, chain = _mkdir_parent(target, parent, protected)
        stage = f".{kind}-import-" + secrets.token_hex(16)
        os.mkdir(stage, mode=0o700, dir_fd=parent_fd)
        info = os.stat(stage, dir_fd=parent_fd, follow_symlinks=False)
        stage_identity = (info.st_dev, info.st_ino)
        stage_path = target.parent / stage
        stage_fd = os.open(stage, os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd)
        _check_import_stage(target, stage_path, stage_fd, parent_fd, chain, protected)
        home = core.create(name, runtime, path=stage_path / "home", with_skills=False)
        _check_import_stage(target, stage_path, stage_fd, parent_fd, chain, protected)
        for filename, raw in documents.items():
            if filename == "AGENTS.md" and reviewed_plan is None:
                private["AGENTS.md"] = raw
            content = _portable_document_text(filename, raw)
            # Preserve source bytes exactly except for the explicitly wrapped AGENTS.md.
            (home / filename).write_bytes(content.encode("utf-8"))
            (home / filename).chmod(0o600)
        if skills and kind == "hermes":
            instructions = home / "AGENTS.md"
            instructions.write_text(
                instructions.read_text(encoding="utf-8")
                + "\n\n## Native skill portability\n\n"
                "Skills are standard Agent Skills under skills/<name>/SKILL.md. "
                "Use your harness's native skill loader or read that file, then load referenced files relative to its directory. "
                "If a skill mentions Hermes skill_view or skill_manage, use native skill discovery and file editing instead. "
                "Use native terminal, read, write, and search tools for equivalent operations. "
                "Do not assume that a Hermes-specific tool or permission exists; report unsupported requirements rather than bypassing policy. "
                "Skill scripts are not translated or executed by import.\n",
                encoding="utf-8",
            )
        for relative, (raw, mode) in skills.items():
            destination = home / "skills" / relative
            missing = []
            parent = destination.parent
            while not parent.exists():
                missing.append(parent)
                parent = parent.parent
            for directory in reversed(missing):
                directory.mkdir(mode=0o700)
            with destination.open("xb") as stream:
                os.fchmod(stream.fileno(), mode)
                stream.write(raw)
        private_root = home / ".runtime" / kind
        (home / ".runtime").mkdir(mode=0o700)
        private_root.mkdir(mode=0o700)
        for filename, raw in private.items():
            destination = private_root / filename
            destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            destination.write_bytes(raw)
            destination.chmod(0o600)
        report.update(status="imported")
        if kind == "hermes":
            from .compatibility import mark_copied

            mark_copied(report["compatibility"]["readiness"])
        private_receipt = {
            **report,
            "source_path": str(selected),
            "destination_path": str(target),
        }
        receipt = private_root / "IMPORT-RECEIPT.json"
        receipt.write_text(
            json.dumps(private_receipt, indent=2) + "\n", encoding="utf-8"
        )
        receipt.chmod(0o600)
        from .native_config import sync

        _check_import_stage(target, stage_path, stage_fd, parent_fd, chain, protected)
        sync(home)
        _check_import_stage(target, stage_path, stage_fd, parent_fd, chain, protected)
        if core._git(home, "status", "--porcelain").stdout:
            core.commit(home, f"Import {source_label} agent definition")
        snap.verify()
        _check_import_stage(target, stage_path, stage_fd, parent_fd, chain, protected)
        # Move the completed home into the stage's sibling namespace atomically.
        expected = os.stat("home", dir_fd=stage_fd, follow_symlinks=False)
        _publish(stage_fd, parent_fd, target.name)
        published = True
        os.fsync(stage_fd)
        os.fsync(parent_fd)
        fresh, current = _open_dir(target.parent)
        try:
            actual = os.stat(target.name, dir_fd=fresh, follow_symlinks=False)
            if chain != current or not os.path.samestat(expected, actual):
                raise ImportErrorSafe("published destination binding changed")
        finally:
            os.close(fresh)
        core.load(target)
        snap.verify()
        return report
    except ImportErrorSafe:
        if published:
            raise ImportErrorSafe(
                "import was published but final verification failed; inspect destination before retrying"
            ) from None
        raise
    except (OSError, UnicodeError):
        if published:
            raise ImportErrorSafe(
                "import was published but final verification failed; inspect destination before retrying"
            ) from None
        raise ImportErrorSafe(
            f"cannot safely import {source_label} source; details suppressed"
        ) from None
    finally:
        if parent_fd is not None:
            try:
                if stage_fd is not None and stage_identity is not None:
                    try:
                        info = os.stat(stage, dir_fd=parent_fd, follow_symlinks=False)
                    except FileNotFoundError:
                        info = None
                    if (
                        info is not None and (info.st_dev, info.st_ino) == stage_identity
                        and os.path.samestat(info, os.fstat(stage_fd))
                        and (sys.platform != "linux" or not _stage_has_mounts(stage_fd))
                    ):
                        shutil.rmtree(stage, dir_fd=parent_fd)
            finally:
                if stage_fd is not None:
                    os.close(stage_fd)
                os.close(parent_fd)
