"""Offline structural checks; never launch a runtime or contact integrations."""

import json
import os
import re
import stat
import tomllib
from pathlib import Path

from . import core
from .capabilities import for_runtime
from .hermes_import import Snapshot, _absolute
from .runtimes import RUNTIMES, SKILL_LINKS, render


def _json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result

    def constant(value):
        raise ValueError("nonstandard JSON constant")

    return json.loads(raw, object_pairs_hook=pairs, parse_constant=constant)


def _openclaw_history(home):
    from .openclaw_import import NOT_TRANSFERRED, PORTABLE_DOCUMENTS

    unavailable = {"status": "unavailable"}
    try:
        # Optional history has its own snapshot, not the structural check's status.
        snap = Snapshot()
        raw = snap.read(home / ".runtime/openclaw/IMPORT-RECEIPT.json")
        snap.verify()
        if raw is None:
            return None
        receipt = _json(raw)
    except (OSError, core.HomeError, ValueError, RecursionError):
        return unavailable
    if (
        not isinstance(receipt, dict)
        or type(receipt.get("schema_version")) is not int
        or receipt["schema_version"] != 1
        or receipt.get("source") != "openclaw-workspace"
        or receipt.get("status") != "imported"
        or receipt.get("activation_ready") is not False
        or receipt.get("not_transferred") != list(NOT_TRANSFERRED)
    ):
        return unavailable
    files = receipt.get("files")
    if (
        not isinstance(files, list)
        or len(files) > len(PORTABLE_DOCUMENTS)
        or any(name not in PORTABLE_DOCUMENTS for name in files)
        or files != sorted(set(files))
    ):
        return unavailable
    memory = receipt.get("curated_memory")
    if memory not in ("selected", "not-selected", "missing") or (
        ("MEMORY.md" in files) != (memory == "selected")
    ):
        return unavailable
    return {
        "status": "recorded",
        "imported_documents": files,
        "not_transferred": list(NOT_TRANSFERRED),
        "next_action": "Before first launch, confirm model access and review native tool permissions.",
    }


def verify_home(home, probe_versions=False, *, check_credentials=True):
    """Return content-free findings; success is not runtime or privacy certification."""
    findings = []
    adapters = []
    runtime = None
    history_home = None

    def add(identifier, status, consequence, next_action):
        findings.append(
            {
                "id": identifier,
                "status": status,
                "consequence": consequence,
                "next_action": next_action,
            }
        )

    try:
        if os.name != "posix":
            raise ValueError("offline verification requires POSIX file safety")
        home = _absolute(Path(home))
        snap = Snapshot()
        snap.directory(home)
        history_home = home
        snap.directory(home / ".git")
        manifest = _json(snap.read(home / "soulsteads.json") or b"null")
        if (
            not isinstance(manifest, dict)
            or type(manifest.get("schema_version")) is not int
            or manifest["schema_version"] != 1
            or not isinstance(manifest.get("name"), str)
            or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", manifest["name"])
            or manifest.get("runtime") not in RUNTIMES
        ):
            raise ValueError("invalid manifest")
        runtime = manifest["runtime"]
        from .learning import validate as validate_learning
        from .native_config import plan, validate_hindsight

        learning = manifest.get("learning")
        validate_learning(learning)
        validate_hindsight(manifest.get("hindsight"))
        from .memory_automation import effective_policy, enabled
        from .memory_automation import validate as validate_automation

        automation = manifest.get("hindsight_automation")
        validate_automation(automation, manifest.get("hindsight"))
        effective_policy(manifest.get("hindsight_policy", {}))
        for filename in core._PERSONA_FILES:
            raw = snap.read(home / filename)
            if raw is None:
                add(
                    "identity-files",
                    "failed",
                    "A required identity file is missing.",
                    "Restore the required Home documents.",
                )
                break
            raw.decode("utf-8")
        else:
            add(
                "identity-files",
                "passed",
                "Required identity files are readable.",
                "Confirm actual instruction loading in a separately authorized runtime test.",
            )
        opencode_jsonc_present = snap.read(home / "opencode.jsonc") is not None
        for filename in render(
            runtime,
            hindsight=manifest.get("hindsight"),
            learning=learning,
            automation=automation,
        ):
            raw = snap.read(home / filename)
            if raw is None:
                if filename == "opencode.json" and opencode_jsonc_present:
                    continue
                add(
                    "runtime-config",
                    "failed",
                    "A runtime configuration file is missing.",
                    "Review the selected adapter and restore its configuration.",
                )
                break
            if filename.endswith(".json"):
                if not isinstance(_json(raw), dict):
                    raise ValueError("runtime config must be an object")
            elif filename.endswith(".toml"):
                tomllib.loads(raw.decode("utf-8"))
            else:
                raw.decode("utf-8")
        else:
            add(
                "runtime-config",
                "needs-review" if opencode_jsonc_present else "passed",
                "OpenCode JSONC is present; this verifier does not parse that format, and managed refresh does not support it."
                if opencode_jsonc_present
                else "Adapter files have valid basic syntax.",
                "Use OpenCode settings commands, or explicitly convert only the single native document (opencode.jsonc) to valid JSON before a managed refresh."
                if opencode_jsonc_present
                else "Native configuration semantics, dependencies and credentials remain unverified.",
            )

        def native_read(path):
            raw = snap.read(path)
            return None if raw is None else raw.decode("utf-8")

        if opencode_jsonc_present:
            add(
                "native-projections",
                "needs-review",
                "Managed native projections cannot be assessed because OpenCode JSONC is unsupported by refresh.",
                "Use OpenCode settings commands, or explicitly convert only the JSONC document to valid JSON before a managed refresh; review the diff before any refresh.",
            )
        else:
            writes, _ = plan(home, manifest, read=native_read)
            add(
                "native-projections",
                "needs-review" if writes or "managed_files" not in manifest else "passed",
                "Native projections need an explicit refresh or legacy upgrade."
                if writes or "managed_files" not in manifest
                else "Native instruction projections match the canonical Home files.",
                "Run soulsteads config <home> --sync, then inspect the diff and start or reload the native harness."
                if writes or "managed_files" not in manifest
                else "Harness trust, instruction following, resume and compaction still require native qualification.",
            )
        adapters = [
            {
                "runtime": name,
                "paths": list(
                    render(
                        name,
                        hindsight=manifest.get("hindsight"),
                        learning=learning,
                        automation=automation,
                    )
                ),
                "skill_paths": list(SKILL_LINKS),
                "mechanism": "native reference"
                if name in ("opencode", "claude")
                else "generated native projection",
                "evidence": "offline-structural",
                "runtime_version": "unverified",
                "mode": "home-root",
                "reload": "Start a fresh native session after an explicit refresh; resume and compaction are unverified.",
                "trust": "Native project trust, MCP approval and permission settings remain authoritative.",
                "capabilities": for_runtime(name),
                "learning": {
                    "mode": learning["mode"]
                    if learning is not None
                    else "legacy-guidance",
                    "target_count": len(learning["skills"])
                    if learning is not None
                    else 0,
                },
                "memory_automation": automation or {"recall": False, "retain": False},
            }
            for name in RUNTIMES
        ]
        add(
            "learning-policy",
            "passed",
            "The explicit learning policy has valid structure and existing scope targets."
            if learning is not None
            else "No explicit learning mode is configured; existing guidance is retained.",
            "Review the selected mode and diff; native permissions enforce access and model behavior remains unverified.",
        )
        hindsight = manifest.get("hindsight")
        if hindsight is not None:
            if check_credentials:
                present = bool(os.environ.get(hindsight["token_env"]))
                add(
                    "memory-credential",
                    "passed" if present else "needs-review",
                    "The referenced credential environment variable is set; its validity is unverified."
                    if present
                    else "The referenced credential environment variable is not set.",
                    "Supply the credential through the harness environment, never in native files or Git.",
                )
            add(
                "memory-qualification",
                "needs-review",
                "MCP configuration is prepared, not live Hindsight qualification or native approval.",
                "Use a separately authorized synthetic bank to test discovery, explicit recall and retain, and exact-bank readback; check native approval and server availability. Old Pi packages without native MCP are unsupported.",
            )
        if enabled(automation):
            add(
                "memory-automation-qualification",
                "needs-review",
                "Native memory callbacks are configured; live injection, retention and hook trust are unverified.",
                "Review the generated code, approve native hooks/extensions, and qualify against an authorized synthetic bank before use. Restart sessions after policy changes.",
            )
        aliases = {}
        for relative, target in SKILL_LINKS.items():
            alias = home / relative
            snap.directory(alias.parent)
            info = alias.lstat()
            if not stat.S_ISLNK(info.st_mode) or os.readlink(alias) != target:
                raise ValueError("unsafe skill alias")
            aliases[alias] = (
                info.st_dev,
                info.st_ino,
                info.st_mtime_ns,
                info.st_ctime_ns,
            )
        snap.directory(home / "skills")
        for entry in (home / "skills").iterdir():
            if entry.is_dir():
                snap.directory(entry)
                if snap.read(entry / "SKILL.md") is None:
                    raise ValueError("skill directory lacks metadata")
        pending = [home / "skills"]
        inventory_count = 0
        portability = False
        metadata_unverified = False
        while pending:
            directory = pending.pop()
            snap.directory(directory)
            for entry in directory.iterdir():
                inventory_count += 1
                if inventory_count > 10000:
                    raise ValueError("excessive skill inventory")
                info = entry.lstat()
                if stat.S_ISDIR(info.st_mode):
                    if len(entry.relative_to(home).parts) > 32:
                        raise ValueError("excessive skill nesting")
                    pending.append(entry)
                else:
                    raw = snap.read(entry)
                    if entry.name != "SKILL.md":
                        continue
                    from .hermes_import import ImportErrorSafe, require_yaml

                    try:
                        require_yaml()
                    except ImportErrorSafe:
                        metadata_unverified = True
                    else:
                        from .skill_conversion import convert_skill

                        convert_skill(raw, entry.parent.name)
                    text = raw.decode("utf-8")
                    portability |= bool(
                        re.search(
                            r"\b(skill_view|skill_manage|execute_code|hindsight_recall|"
                            r"hindsight_retain|hindsight_reflect|session_search)\b",
                            text,
                        )
                    )
        add(
            "skill-metadata",
            "needs-review" if metadata_unverified else "passed",
            "Skill metadata parsing requires the optional Hermes extra."
            if metadata_unverified
            else "Local skill documents passed metadata validation.",
            "Install soulsteads[hermes] to validate YAML skill metadata; no scripts are executed."
            if metadata_unverified
            else "Confirm skill discovery with the native runtime separately.",
        )
        if portability:
            add(
                "skill-portability",
                "needs-review",
                "Some skill text mentions tools that may be Hermes-specific.",
                "Review native tool equivalents; this heuristic is not an exhaustive dependency audit.",
            )
        receipt_raw = snap.read(home / ".runtime/hermes/IMPORT-RECEIPT.json")
        if receipt_raw is not None:
            receipt = _json(receipt_raw)
            if (
                not isinstance(receipt, dict)
                or receipt.get("status") != "imported"
                or not isinstance(receipt.get("unsupported"), list)
                or not all(isinstance(value, str) for value in receipt["unsupported"])
            ):
                raise ValueError("invalid import receipt")
            add(
                "migration-follow-up",
                "needs-review" if receipt["unsupported"] else "passed",
                "The import receipt records manual migration work."
                if receipt["unsupported"]
                else "No manual work was listed in the original import receipt.",
                "Review the private receipt; it is historical evidence, not proof of current integration health.",
            )
        snap.read(home / ".gitignore")
        snap.read(home / ".git/index")
        snap.read(home / ".git/config")
        tracked = core._git(
            home, "-c", "core.fsmonitor=false", "ls-files", "-z"
        ).stdout.split("\0")[:-1]
        def private_path(path: str) -> bool:
            return (
                core._secret_path(Path(path))
                or Path(path).parts[0] == ".runtime"
                or (path.startswith("workspace/") and not core._workspace_file_path(path))
            )

        unsafe = any(private_path(path) for path in tracked)
        probes = (
            ".env",
            ".env.local",
            "auth.json",
            "credentials",
            "secrets",
            ".runtime/",
            ".runtime/hermes/config.yaml",
            ".runtime/hermes/IMPORT-RECEIPT.json",
            ".runtime/hermes/.env",
            ".runtime/hermes/hindsight/config.json",
        )
        ignored = all(
            core._git(
                home,
                "-c",
                "core.fsmonitor=false",
                "check-ignore",
                "--no-index",
                "-q",
                "--",
                probe,
                check=False,
            ).returncode
            == 0
            for probe in probes
        )
        untracked = core._git(
            home,
            "-c",
            "core.fsmonitor=false",
            "ls-files",
            "--cached",
            "--others",
            "--exclude-standard",
            "-z",
        ).stdout.split("\0")[:-1]
        unsafe |= any(private_path(path) for path in untracked)
        add(
            "private-storage",
            "failed" if unsafe or not ignored else "passed",
            "Private paths must be ignored and absent from the Git index.",
            "Review Git tracking locally; this is not a secret-content scan or history audit.",
        )
        snap.verify()
        for alias, identity in aliases.items():
            info = alias.lstat()
            if (
                info.st_dev,
                info.st_ino,
                info.st_mtime_ns,
                info.st_ctime_ns,
            ) != identity or os.readlink(alias) != SKILL_LINKS[
                alias.relative_to(home).as_posix()
            ]:
                raise ValueError("skill alias changed")
    except (
        OSError,
        ValueError,
        core.HomeError,
        UnicodeError,
        TypeError,
        RecursionError,
    ):
        add(
            "home-safety",
            "failed",
            "Home structure could not be safely verified.",
            "Review file types, permissions, size limits and configuration locally.",
        )
    report = {
        "schema_version": 1,
        "scope": "offline-structural",
        "status": (
            "failed"
            if any(f["status"] == "failed" for f in findings)
            else "needs-review"
            if any(f["status"] == "needs-review" for f in findings)
            else "passed"
        ),
        "activation_ready": False,
        "selected_runtime": runtime,
        "native_adapters": adapters,
        "findings": findings,
        "not_verified": [
            "runtime-execution",
            "model-access",
            "provider-identity",
            "provider-fallback",
            "chat-ownership-routing",
            "network-permissions",
            "external-memory",
            "mcp-connectivity",
            "permissions-equivalence",
            "secret-content",
        ],
    }
    if history_home is not None:
        openclaw_migration = _openclaw_history(history_home)
        if openclaw_migration is not None:
            report["openclaw_migration"] = openclaw_migration
    if probe_versions:
        from .version_probe import probe_all

        report["version_probe"] = probe_all(RUNTIMES)
    return report
