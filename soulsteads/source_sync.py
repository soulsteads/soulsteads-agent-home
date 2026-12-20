"""Preview and apply one-way updates to an existing local Agent Home."""

import hashlib
import json
import os
from pathlib import Path

from . import core, hermes_import as hermes
from .publication import PublicationError, cooperative_lock, publish_bytes, publish_file

DOCUMENTS = ("AGENTS.md", "MEMORY.md", "SOUL.md", "USER.md")


def _digest(raw):
    return None if raw is None else hashlib.sha256(raw).hexdigest()


def _read_documents(kind, snap, root, workspace, profile, names):
    if kind == "openclaw":
        snap.directory(root)
        docs = {name: snap.read(root / name) for name in names}
        return {name: raw for name, raw in docs.items() if raw is not None}, set()
    selected = hermes._profile_path(root, profile)
    snap.directory(selected)
    if workspace is not None:
        snap.directory(workspace)
    disabled = set()
    if {"USER.md", "MEMORY.md"}.intersection(names):
        raw = snap.read(selected / "config.yaml")
        if raw is not None:
            disabled = hermes._disabled_context_documents(hermes._yaml(raw, allow_aliases=True))
    return hermes._profile_documents(snap, selected, workspace, names, disabled), disabled


def _rebind(home, chain):
    fd, current = hermes._open_dir(home)
    os.close(fd)
    if chain != current:
        raise core.HomeError("Home directory changed during sync")


def _skill_plan(kind, root, profile, names, source, home, destination):
    from . import openclaw_import

    if kind == "hermes":
        selected = hermes._profile_path(root, profile)
        config = hermes._yaml(source.read(selected / "config.yaml") or b"{}", allow_aliases=True)
        incoming = hermes._skills(selected, config, source, "cli", [], names=set(names))
    else:
        incoming = openclaw_import._skills(root, names, source, missing_ok=True)

    skill_root = home / "skills"
    active = {path.parts[0] for path in incoming}
    if active:
        try:
            destination.directory(skill_root)
        except FileNotFoundError:
            pass  # The selected skill read below records the missing ancestor.
    roots = []
    for name in sorted(active):
        directory = skill_root / name
        try:
            destination.directory(directory)
        except FileNotFoundError:
            if destination.read(directory / "SKILL.md") is not None or not (
                {directory, skill_root} & destination.absent
            ):
                raise core.HomeError("destination skill appeared during sync preview")
        else:
            roots.append(directory)
    existing = dict(openclaw_import._skill_trees(roots, destination))
    states = {name: "missing" for name in names}
    for name in sorted(active):
        states[name] = "unchanged" if skill_root / name in roots else "create"
    updates = {}
    for path, candidate in sorted(incoming.items()):
        target = Path("skills") / path
        if not core._allowed_path(str(target)) or any(
            part.startswith(".") or "\\" in part for part in path.parts
        ) or (path.name == "SKILL.md" and len(path.parts) != 2):
            raise core.HomeError("unsafe selected skill path")
        if path not in existing:
            # Also reject a file/directory collision before any writes take place.
            if destination.read(home / target) is not None:
                raise core.HomeError("destination skill changed during sync preview")
        if existing.get(path) != candidate:
            updates[str(target)] = candidate
            if states[path.parts[0]] == "unchanged":
                states[path.parts[0]] = "update"

    def inventory(files):
        return [(str(path), _digest(raw), mode) for path, (raw, mode) in sorted(files.items())]

    dirs = sorted(
        str(path.relative_to(skill_root)) for path in destination.dirs
        if path.is_relative_to(skill_root) and path != skill_root
    )
    return states, updates, [states, dirs, inventory(existing), inventory(incoming)]


def _skill_parent(home, path, chain, root_fd, destination, created):
    """Open/create only parents admitted by the plan, without following links."""
    fd = os.dup(root_fd)
    current = home
    expected_chain = list(chain)
    try:
        for part in path.parts:
            current /= part
            expected = created.get(current)
            if current in destination.dirs:
                expected = destination.dirs[current][0][-1]
            if expected is None:
                if not any(p in destination.absent for p in (current, *current.parents)):
                    raise core.HomeError("skill parent was not admitted by sync preview")
                os.mkdir(part, mode=0o700, dir_fd=fd)
                # Mark a directory effect before any fallible follow-up, for recovery.
                created[current] = None
                os.fsync(fd)
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
            info = os.fstat(fd)
            actual = (info.st_dev, info.st_ino, info.st_mode, info.st_uid)
            if expected is None:
                if info.st_uid != os.getuid() or info.st_mode & 0o077:
                    raise core.HomeError("unsafe newly created skill directory")
                created[current] = actual
            elif actual != expected:
                raise core.HomeError("skill parent changed during sync")
            expected_chain.append(actual)
        rebound, found = hermes._open_dir(current)
        os.close(rebound)
        if found != expected_chain:
            raise core.HomeError("skill parent changed during sync")
        return fd, current, expected_chain
    except BaseException:
        os.close(fd)
        raise


def _apply(home, root_fd, chain, source, destination, updates, skills, protected):
    changed = False
    created = {}
    try:
        hermes._check_destination_placement(home, home, root_fd, chain, protected)
        with cooperative_lock(root_fd):
            _rebind(home, chain)
            hermes._check_destination_placement(home, home, root_fd, chain, protected)
            core._assert_clean(home)
            # Git status can hide changes to paths carrying these index flags.
            paths = list(updates) + list(skills)
            for start in range(0, len(paths), 32):
                batch = paths[start : start + 32]
                tracked = core._git(home, "--literal-pathspecs", "ls-files", "-v", "-z", "--", *batch, text=False).stdout
                if any(not item.startswith(b"H ") for item in tracked.split(b"\0") if item):
                    raise core.HomeError("sync requires normally tracked destination files")
                if skills:
                    ignored = core._git(home, "check-ignore", "--", *batch, check=False, text=False)
                    if ignored.returncode != 1:
                        raise core.HomeError("sync requires destination files visible to Git")
            source.verify()
            destination.verify()
            for name, text in updates.items():
                _rebind(home, chain)
                old = destination.files.get(home / name)
                publish_file(root_fd, name, text, expected=old[1] if old else None)
                changed = True
            for name, (data, mode) in skills.items():
                path = Path(name)
                parent_fd, parent, parent_chain = _skill_parent(
                    home, path.parent, chain, root_fd, destination, created,
                )
                try:
                    old = destination.files.get(home / path)
                    publish_bytes(parent_fd, path.name, data, expected=old[1] if old else None, mode=mode)
                    changed = True
                    _rebind(parent, parent_chain)
                finally:
                    os.close(parent_fd)
            _rebind(home, chain)
    except (core.HomeError, OSError) as exc:
        if changed or created or (isinstance(exc, PublicationError) and exc.published):
            raise core.HomeError(
                "sync stopped after Home files or directories may have changed; inspect Git status and the unstaged diff"
            ) from None
        raise


def sync_home(
    home, kind, source, *, workspace=None, profile="default", files=(),
    include_memory=False, skills=(), apply=None,
):
    """Return a content-bound plan or apply exactly the updates approved by its ID."""
    if kind not in {"openclaw", "hermes"}:
        raise core.HomeError("unsupported sync source")
    if set(files) - set(DOCUMENTS) or len(set(files)) != len(files):
        raise core.HomeError("select each supported document at most once")
    if "MEMORY.md" in files and not include_memory:
        raise core.HomeError("MEMORY.md requires --include-memory")
    if len(skills) > hermes.MAX_ENTRIES or any(
        not isinstance(name, str) or len(name) > 64 or not hermes.SLUG.fullmatch(name)
        for name in skills
    ) or len(set(skills)) != len(skills):
        raise core.HomeError("select each skill at most once by lowercase hyphenated name")
    names = sorted(
        files or (name for name in DOCUMENTS if include_memory or name != "MEMORY.md")
    )

    home = hermes._absolute(home)
    root = hermes._absolute(source)
    workspace = hermes._absolute(workspace) if workspace is not None else None
    for path in (root, workspace):
        if path is not None and (home == path or path in home.parents or home in path.parents):
            raise core.HomeError("sync source and destination must not overlap")

    try:
        return _sync(home, kind, root, workspace, profile, names, sorted(skills), apply)
    except (UnicodeError, OSError):
        raise core.HomeError("cannot safely read or sync files; file details suppressed") from None


def _sync(home, kind, root, workspace, profile, names, skill_names, apply):
    source, destination = hermes.Snapshot(), hermes.Snapshot()
    root_fd, chain = hermes._open_dir(home)
    try:
        protected = tuple(path for path in (root, workspace) if path is not None)
        hermes._check_destination_placement(home, home, root_fd, chain, protected)
        manifest_path = home / "soulsteads.json"
        manifest = destination.read(manifest_path)
        manifest_text = manifest.decode("utf-8") if manifest is not None else None
        config = core._validate_home(home, reader=lambda _: manifest_text)
        documents, disabled = _read_documents(kind, source, root, workspace, profile, names)
        files, updates, records = {}, {}, []
        for name in names:
            raw = documents.get(name)
            if raw is None:
                files[name] = "disabled" if name in disabled else "missing"
                records.append((name, files[name]))
                continue
            current = destination.read(home / name)
            text = hermes._portable_document_text(name, raw)
            candidate = text.encode("utf-8")
            if current == candidate:
                files[name] = "unchanged"
            else:
                files[name] = "create" if current is None else "update"
                updates[name] = text
            records.append((name, _digest(current), _digest(candidate)))
        skill_updates = {}
        if skill_names:
            statuses, skill_updates, skill_records = _skill_plan(
                kind, root, profile, skill_names, source, home, destination,
            )
            records.append(["skills", skill_records, [
                (str(path), _digest(raw), info[2])
                for path, (raw, info) in sorted(source.files.items())
            ]])
        source.verify()
        destination.verify()
        _rebind(home, chain)
        plan_data = [
            1, kind, str(root), str(workspace) if workspace is not None else None,
            profile, str(home), chain[-1], _digest(manifest), records,
        ]
        plan_id = hashlib.sha256(json.dumps(plan_data, separators=(",", ":")).encode()).hexdigest()
        status = "preview"
        if apply is not None:
            if apply != plan_id:
                raise core.HomeError("sync plan does not match; run a fresh preview")
            if updates or skill_updates:
                _apply(home, root_fd, chain, source, destination, updates, skill_updates, protected)
            status = "applied" if updates or skill_updates else "unchanged"
        report = {
            "agent": config["name"], "source": kind, "status": status,
            "plan_id": plan_id, "files": files,
        }
        if skill_names:
            report["skills"] = statuses
        return report
    finally:
        os.close(root_fd)
