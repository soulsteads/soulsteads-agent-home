"""Preview and apply one-way document updates to an existing, local Agent Home."""

import hashlib
import json
import os

from . import core, hermes_import as hermes
from .publication import PublicationError, cooperative_lock, publish_file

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


def _apply(home, root_fd, chain, source, destination, updates):
    changed = False
    try:
        with cooperative_lock(root_fd):
            _rebind(home, chain)
            core._assert_clean(home)
            # Git status can hide changes to paths carrying these index flags.
            tracked = core._git(home, "ls-files", "-v", "-z", "--", *updates).stdout
            if any(not item.startswith("H ") for item in tracked.split("\0") if item):
                raise core.HomeError("sync requires normally tracked destination documents")
            source.verify()
            destination.verify()
            for name, text in updates.items():
                _rebind(home, chain)
                old = destination.files.get(home / name)
                publish_file(root_fd, name, text, expected=old[1] if old else None)
                changed = True
            _rebind(home, chain)
    except (core.HomeError, OSError) as exc:
        if changed or (isinstance(exc, PublicationError) and exc.published):
            raise core.HomeError(
                "sync stopped after a Home document may have changed; inspect the unstaged Git diff"
            ) from None
        raise


def sync_home(
    home, kind, source, *, workspace=None, profile="default", files=(),
    include_memory=False, apply=None,
):
    """Return a content-bound plan or apply exactly the updates approved by its ID."""
    if kind not in {"openclaw", "hermes"}:
        raise core.HomeError("unsupported sync source")
    if set(files) - set(DOCUMENTS) or len(set(files)) != len(files):
        raise core.HomeError("select each supported document at most once")
    if "MEMORY.md" in files and not include_memory:
        raise core.HomeError("MEMORY.md requires --include-memory")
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
        return _sync(home, kind, root, workspace, profile, names, apply)
    except (UnicodeError, OSError):
        raise core.HomeError("cannot safely read or sync documents; file details suppressed") from None


def _sync(home, kind, root, workspace, profile, names, apply):
    source, destination = hermes.Snapshot(), hermes.Snapshot()
    root_fd, chain = hermes._open_dir(home)
    try:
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
            if updates:
                _apply(home, root_fd, chain, source, destination, updates)
            status = "applied" if updates else "unchanged"
        return {
            "agent": config["name"], "source": kind, "status": status,
            "plan_id": plan_id, "files": files,
        }
    finally:
        os.close(root_fd)
