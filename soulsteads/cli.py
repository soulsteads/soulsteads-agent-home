"""Soulsteads command-line entry point."""

import argparse
import json
import os
import signal
import subprocess
import sys
from functools import partial
from pathlib import Path

from . import __version__
from .paths import agents_dir
from .runtimes import RUNTIMES
from ._platform.platform_json_pairs import unique_object_pairs


NATIVE_CLIENTS = ("codex", "opencode", "pi")


def _learning_options(command):
    from .learning import MODES

    command.add_argument(
        "--learning",
        choices=MODES,
        help="Skill learning guidance (new homes: off); native permissions still apply",
    )
    command.add_argument(
        "--learning-skill",
        action="append",
        default=[],
        metavar="NAME",
        help="Existing local skill whose SKILL.md may receive scoped procedural corrections; repeat with --learning scoped-apply or auto",
    )


def _learning_policy(args):
    from .learning import SCOPED_MODES

    if args.learning_skill and args.learning not in SCOPED_MODES:
        raise ValueError("--learning-skill requires --learning scoped-apply or auto")
    return {"mode": args.learning, "skills": args.learning_skill}


def parser():
    result = argparse.ArgumentParser(
        prog="soulsteads",
        description="Create and manage durable, Git-tracked agent homes: agent files, skills, and configuration. Homes prepare agents; they do not run model sessions.",
        epilog="Next: use `soulsteads --help` to choose a command, then follow README.md: Get started for a first home and Configure and launch for runtime setup.",
    )
    result.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    result.add_argument(
        "--agents-dir",
        type=Path,
        default=agents_dir(),
        help="Parent for agent names (default: ~/.soulsteads/home/agents)",
    )
    commands = result.add_subparsers(dest="command", required=True)
    create = commands.add_parser(
        "create", help="Create a new agent and initial local Git commit"
    )
    create.add_argument("name")
    create.add_argument("--runtime", required=True, choices=RUNTIMES)
    create.add_argument(
        "--path",
        type=Path,
        help="Explicit destination instead of the default parent/name",
    )
    create.add_argument(
        "--no-skills", action="store_true", help="Omit bundled starter skills"
    )
    _learning_options(create)
    importer = commands.add_parser(
        "import-hermes", help="Inspect or import a local Hermes profile into a new home"
    )
    importer.add_argument("name")
    importer.add_argument(
        "--source", type=Path, required=True, help="Parent Hermes home"
    )
    importer.add_argument("--profile", help="Hermes profile (defaults to default except for --preview-link)")
    importer.add_argument("--runtime", required=True, choices=RUNTIMES)
    importer.add_argument("--path", type=Path)
    importer.add_argument(
        "--platform", default="cli", help="Source skill-filter platform"
    )
    importer.add_argument(
        "--workspace", type=Path, help="Explicit instruction-file fallback"
    )
    importer.add_argument(
        "--include-secrets",
        action="store_true",
        help="Preserve .env privately; never load it",
    )
    importer.add_argument(
        "--allow-partial",
        action="store_true",
        help="Acknowledge reported manual migration work",
    )
    import_mode = importer.add_mutually_exclusive_group()
    import_mode.add_argument(
        "--apply",
        action="store_true",
        help="Import immediately without binding an earlier inspection",
    )
    import_mode.add_argument(
        "--review", action="store_true",
        help="Preview an exact import plan and its private destination without writing",
    )
    import_mode.add_argument(
        "--apply-reviewed", metavar="PLAN_ID",
        help="Create a new Home only if the exact reviewed import plan still matches",
    )
    import_mode.add_argument(
        "--preview-link", action="store_true",
        help="Check an explicit workspace and Hermes profile for a future Codex link",
    )
    hermes_run = commands.add_parser(
        "run-hermes", help="Review a read-only Hermes selection or launch it in private native Codex"
    )
    hermes_run.add_argument("name")
    hermes_run.add_argument("--source", type=Path, required=True)
    hermes_run.add_argument("--profile", default="default")
    hermes_run.add_argument("--workspace", type=Path, required=True)
    hermes_run.add_argument("--codex-home", type=Path, required=True, help="Dedicated private Codex sign-in directory")
    hermes_run.add_argument("--model", required=True, help="Explicit native Codex model")
    hermes_run.add_argument(
        "--restriction", choices=("high", "medium", "low"), default="medium",
        help="Project filesystem scope for native Codex (default: medium)",
    )
    hermes_run.add_argument(
        "--additional-write-root", type=Path,
        help="Existing additional output directory explicitly required by low restriction",
    )
    hermes_run.add_argument("--include-memory", action="store_true", help="Approve eligible local MEMORY.md for this selection")
    hermes_run.add_argument("--mcp-config", type=Path, help="Explicitly approve a separate native Codex stdio MCP policy file")
    hermes_run.add_argument("--deny-read", type=Path, action="append", default=[])
    hermes_run.add_argument("--use-https-proxy", action="store_true", help="Explicitly use the caller's HTTPS_PROXY for the native client")
    hermes_run.add_argument(
        "--app-server", action="store_true",
        help="Review or launch a private Codex app-server over stdio for a trusted local client",
    )
    hermes_mode = hermes_run.add_mutually_exclusive_group()
    hermes_mode.add_argument("--launch", metavar="REVIEW_ID", help="Launch an unchanged reviewed selection")
    hermes_mode.add_argument("--session", action="store_true", help="Interactively link, review, launch and unlink without storing a binding")
    hermes_run.add_argument("--prompt-file", type=Path, help="Read the launch prompt from this file instead of stdin")
    hermes_run.add_argument("--json-events", action="store_true", help="Stream native Codex JSON events during launch")
    claw = commands.add_parser(
        "import-openclaw", help="Inspect or import an explicit OpenClaw workspace"
    )
    claw.add_argument("name")
    claw.add_argument("--workspace", type=Path, required=True)
    claw.add_argument("--runtime", required=True, choices=RUNTIMES)
    claw.add_argument("--path", type=Path)
    claw.add_argument(
        "--include-memory", action="store_true",
        help="Copy curated MEMORY.md into the private Git-backed Home",
    )
    claw.add_argument(
        "--skill", action="append", default=[],
        help="Select a portable skill by directory name; repeat as needed",
    )
    claw.add_argument(
        "--apply", action="store_true", help="Create a new Home; otherwise inspect only"
    )
    sync_command = commands.add_parser(
        "sync", help="Preview or apply one-way document and selected skill updates"
    )
    sources = sync_command.add_subparsers(dest="source_kind", required=True)
    for kind in ("hermes", "openclaw"):
        source = sources.add_parser(kind)
        source.add_argument("agent", help="Existing Home name or path")
        source.add_argument(
            "--workspace", type=Path, required=kind == "openclaw",
            help="OpenClaw agent workspace" if kind == "openclaw" else "Hermes instruction-file fallback",
        )
        if kind == "hermes":
            source.add_argument("--source", type=Path, required=True, help="Parent Hermes home")
            source.add_argument("--profile", default="default")
        source.add_argument(
            "--file", action="append", default=[],
            choices=("AGENTS.md", "MEMORY.md", "SOUL.md", "USER.md"),
            help="Limit sync to this document; repeat as needed",
        )
        source.add_argument("--include-memory", action="store_true", help="Allow curated MEMORY.md")
        source.add_argument("--skill", action="append", default=[],
                            help="Select a portable local skill by name; repeat as needed")
        source.add_argument("--apply", metavar="PLAN_ID", help="Apply only the matching preview")
    verify = commands.add_parser(
        "verify", help="Check a Home offline without launching its runtime"
    )
    verify.add_argument("agent")
    verify.add_argument(
        "--format", choices=("json", "text"), default="json",
        help="Output JSON (default) or a human-readable summary",
    )
    verify.add_argument(
        "--probe-versions",
        action="store_true",
        help="Also run each installed harness's version command (read-only, opt-in)",
    )
    verify.add_argument(
        "--no-credential-check",
        action="store_true",
        help="Do not check whether the Home's Hindsight credential variable is set",
    )
    capabilities = commands.add_parser(
        "capabilities",
        help="Show adapter support and qualification limits without probing a runtime",
    )
    capabilities.add_argument("--runtime", choices=RUNTIMES)
    capabilities.add_argument(
        "--probe-versions",
        action="store_true",
        help="Also run each installed harness's version command (read-only, opt-in)",
    )
    config = commands.add_parser(
        "config",
        help="Show or compile native runtime, memory and learning configuration",
    )
    config.add_argument(
        "agent", help="Agent name or path; use ./name for a relative path"
    )
    config.add_argument("--runtime", choices=RUNTIMES)
    config.add_argument("--shared-json", help="Replace canonical model/provider/MCP/permission settings with a JSON object and translate immediately")
    _learning_options(config)
    config.add_argument(
        "--sync",
        action="store_true",
        help="Refresh native configuration from canonical files; no runtime is launched",
    )
    memory = config.add_mutually_exclusive_group()
    memory.add_argument(
        "--hindsight-url",
        help="Explicit HTTPS per-bank Hindsight MCP URL; configure tools only",
    )
    memory.add_argument(
        "--no-hindsight",
        action="store_true",
        help="Remove owned Hindsight MCP configuration",
    )
    config.add_argument(
        "--hindsight-token-env",
        help="Credential environment-variable name, never its value (default: HINDSIGHT_API_TOKEN)",
    )
    config.add_argument(
        "--hindsight-policy-json",
        help="Update selected Home callback limits with a JSON object",
    )
    config.add_argument(
        "--hindsight-status", action="store_true",
        help="Report effective Hindsight policy offline without printing the endpoint or credential",
    )
    for operation in ("recall", "retain"):
        config.add_argument(
            "--hindsight-" + operation,
            action=argparse.BooleanOptionalAction,
            default=None,
            help="Opt in to native automatic memory "
            + operation
            + "; requires a configured bank",
        )
    hook = commands.add_parser(
        "memory-hook", help="Run an opt-in native memory callback (JSON on stdin)"
    )
    hook.add_argument("--runtime", choices=RUNTIMES, required=True)
    hook.add_argument("--event", choices=("prompt", "retain"), required=True)
    commit = commands.add_parser(
        "commit", help="Commit agent configuration and skills locally"
    )
    commit.add_argument("agent")
    commit.add_argument(
        "-m", "--message", help="Commit message (default: local changed-file count)"
    )
    commit.add_argument(
        "--workspace-file",
        action="append",
        default=[],
        metavar="WORKSPACE/PATH",
        help="Include one exact workspace file or tracked deletion; repeat as needed",
    )
    log = commands.add_parser("log", help="Show local agent file history")
    log.add_argument("agent")
    revert = commands.add_parser(
        "revert", help="Restore managed Home files, excluding workspace files, as a new commit"
    )
    revert.add_argument("agent")
    revert.add_argument("revision")
    skill = commands.add_parser(
        "skill", help="Install or review changes to local skills"
    )
    skills = skill.add_subparsers(dest="skill_command", required=True)
    install = skills.add_parser("install")
    install.add_argument("agent")
    install.add_argument("source", type=Path)
    review = skills.add_parser(
        "review", help="Preview a skill body edit from JSON on stdin"
    )
    review.add_argument("agent")
    review.add_argument("name", help="Existing local skill name")
    review.add_argument(
        "--apply", metavar="REVIEW_ID", help="Apply the exact reviewed proposal"
    )
    learn = skills.add_parser("learn", help="Submit a bound skill correction or preview a local correction")
    learn.add_argument("agent")
    learn.add_argument("name")
    bind = skills.add_parser("bind", help="Configure where learning proposals for a skill go")
    bind.add_argument("agent")
    bind.add_argument("name")
    binding = bind.add_mutually_exclusive_group(required=True)
    binding.add_argument("--store", help="Absolute Skillstore path or registry URL")
    binding.add_argument("--off", action="store_true", help="Disable this skill's registry binding")
    bind.add_argument("--version")
    bind.add_argument("--actor")
    bind.add_argument("--token-env")
    bind.add_argument(
        "--reviewer-actor", help="Separate Skillstore service reviewer for auto mode"
    )
    bind.add_argument(
        "--reviewer-token-env", help="Environment variable holding the service reviewer's token"
    )
    bind.add_argument("--no-auto-submit", action="store_true", help="Bind for adoption and local preview only")
    adopt = skills.add_parser("adopt", help="Preview or adopt an exact reviewed Skillstore version")
    adopt.add_argument("agent")
    adopt.add_argument("name")
    adopt.add_argument("version")
    adopt.add_argument("--apply", metavar="REVIEW_ID")
    propose = skills.add_parser("propose", help="Draft a change to one existing skill")
    propose.add_argument("agent")
    propose.add_argument("name")
    propose.add_argument("candidate", type=Path)
    propose.add_argument("--reason", required=True)
    for action, summary in (
        ("show", "Read a private draft and its diff"),
        ("apply", "Approve and apply the exact draft if its base is still current"),
        ("reject", "Discard the exact private draft if its base is still current"),
        ("undo", "Restore the prior skill body if the applied bytes are still current"),
    ):
        command = skills.add_parser(action, help=summary)
        command.add_argument("agent")
        command.add_argument("draft_id")
    run = commands.add_parser(
        "run", help="Launch the selected runtime from its agent home"
    )
    run.add_argument("agent")
    run.add_argument("--dry-run", action="store_true")
    run.add_argument(
        "--allow-context-in-argv",
        action="store_true",
        help="Explicitly permit private Home text in Codex/Claude project process arguments, which other local users may read",
    )
    run.add_argument(
        "--project",
        type=Path,
        help="Use Home identity and skills with a separate native project directory",
    )
    run.add_argument(
        "--credential", action="append", default=[], metavar="ENV=ALIAS[.FIELD]",
        help="Inject one vault value or login field into the runtime environment; repeat as needed",
    )
    native = commands.add_parser(
        "run-native",
        allow_abbrev=False,
        help="Launch the installed client with its own configuration and state",
        description="Run the installed client directly in the current directory or selected project. "
        "The client owns its account, model, instructions, extensions, permissions and sessions.",
        usage="%(prog)s CLIENT [--project DIR] [-- CLIENT_ARGS ...]",
    )
    native.add_argument("client", choices=NATIVE_CLIENTS, metavar="CLIENT", help="codex, opencode or pi")
    native.add_argument("--project", type=Path, metavar="DIR", help="Native client's working directory (default: current directory)")
    vault = commands.add_parser("vault", help="Manage Home credentials in the Linux keyring")
    vault_commands = vault.add_subparsers(dest="vault_command", required=True)
    put = vault_commands.add_parser("set", help="Add or rotate a credential without displaying it")
    put.add_argument("agent")
    put.add_argument("alias")
    put.add_argument("--login", action="store_true", help="Store a username, password and optional URL together")
    put.add_argument("--stdin", action="store_true", help="Read redirected UTF-8 input (JSON object with --login)")
    names = vault_commands.add_parser("list", help="List aliases only (JSON)")
    names.add_argument("agent")
    delete = vault_commands.add_parser("delete", help="Delete a credential from the keyring")
    delete.add_argument("agent")
    delete.add_argument("alias")

    settings = commands.add_parser(
        "settings", help="Inspect and manage native runtime settings"
    )
    settings_commands = settings.add_subparsers(dest="settings_command", required=True)

    def settings_scope(command, *, runtime=True, layers=False):
        command.add_argument(
            "--home",
            type=Path,
            default=Path(
                os.environ.get(
                    "SOULSTEADS_HOME",
                    agents_dir() / "default",
                )
            ),
            help="Agent Home to inspect or change (default: SOULSTEADS_HOME or the default agent Home)",
        )
        if runtime:
            command.add_argument("--runtime", required=True, choices=RUNTIMES)
            command.add_argument(
                "--version",
                help="Observed installed runtime version; omitted versions remain unqualified",
            )
        if layers:
            command.add_argument(
                "--project", type=Path, help="Read-only project configuration layer"
            )
            command.add_argument(
                "--user-dir", type=Path, help="Read-only user configuration layer"
            )

    catalog = settings_commands.add_parser(
        "catalog", help="List known settings and native schema coverage"
    )
    catalog.add_argument("--runtime", required=True, choices=RUNTIMES)
    catalog.add_argument("--version", help="Installed runtime version")

    inspect = settings_commands.add_parser(
        "inspect", help="Inspect resolved settings and their known sources"
    )
    settings_scope(inspect, layers=True)

    get = settings_commands.add_parser(
        "get", help="Read one setting by alias or native JSON Pointer"
    )
    settings_scope(get, layers=True)
    get.add_argument(
        "--key", required=True, help="Common @alias or native JSON Pointer"
    )

    def change_options(command):
        settings_scope(command, layers=False)
        command.add_argument(
            "--plan-file",
            type=Path,
            help="Create a new private JSON plan file without replacing an existing file",
        )
        command.add_argument(
            "--apply",
            action="store_true",
            help="Apply the preview now; otherwise preview only",
        )

    set_command = settings_commands.add_parser(
        "set", help="Preview or apply one JSON-valued setting change"
    )
    change_options(set_command)
    set_command.add_argument(
        "--key", required=True, help="Common @alias or native JSON Pointer"
    )
    set_command.add_argument(
        "--value",
        required=True,
        help="Value encoded as JSON (for example: true, 3, or '{\"x\":1}')",
    )

    unset = settings_commands.add_parser(
        "unset", help="Preview or apply removal of one setting"
    )
    change_options(unset)
    unset.add_argument(
        "--key", required=True, help="Common @alias or native JSON Pointer"
    )

    plan = settings_commands.add_parser(
        "plan", help="Preview a JSON list of set/unset changes"
    )
    change_options(plan)
    plan_input = plan.add_mutually_exclusive_group(required=True)
    plan_input.add_argument("--changes", help="JSON array of {op,path,value?} changes")
    plan_input.add_argument(
        "--changes-file",
        type=Path,
        help="Bounded JSON file containing the changes array",
    )

    apply = settings_commands.add_parser(
        "apply", help="Apply a stored plan after stale-state validation"
    )
    apply.add_argument(
        "--home",
        type=Path,
        default=Path(
            os.environ.get(
                "SOULSTEADS_HOME", agents_dir() / "default"
            )
        ),
    )
    apply.add_argument("--plan-file", type=Path, required=True)

    export = settings_commands.add_parser(
        "export", help="Export a portable redacted settings profile"
    )
    settings_scope(export, layers=False)
    export.add_argument(
        "--output", type=Path, help="Write profile JSON to this file instead of stdout"
    )

    import_command = settings_commands.add_parser(
        "import", help="Preview or apply a portable profile import"
    )
    change_options(import_command)
    import_command.add_argument(
        "--profile",
        type=Path,
        required=True,
        help="Profile JSON exported by settings export",
    )
    return result


def agent_path(value, base):
    path = Path(value).expanduser()
    return (
        path
        if path.is_absolute() or "/" in value or "\\" in value or value == "."
        else base.expanduser() / value
    )


def _settings_json(text, description):
    """Reject ambiguous objects and non-JSON numeric constants at ingress."""

    def pairs(items):
        return unique_object_pairs(items, duplicate_error=lambda _key: ValueError(f"{description} contains duplicate JSON object keys"))

    def constant(_value):
        raise ValueError(f"{description} must contain finite JSON values")

    def finite_float(value):
        import math

        parsed = float(value)
        if not math.isfinite(parsed):
            raise ValueError(f"{description} must contain finite JSON values")
        return parsed

    try:
        parsed = json.loads(
            text,
            object_pairs_hook=pairs,
            parse_constant=constant,
            parse_float=finite_float,
        )
        pending = [(parsed, 0)]
        while pending:
            value, depth = pending.pop()
            if depth > 128:
                raise ValueError(f"{description} exceeds the JSON nesting limit")
            if isinstance(value, dict):
                pending.extend((child, depth + 1) for child in value.values())
            elif isinstance(value, list):
                pending.extend((child, depth + 1) for child in value)
        return parsed
    except json.JSONDecodeError as exc:
        raise ValueError(f"{description} must be valid JSON: {exc.msg}") from exc
    except RecursionError as exc:
        raise ValueError(f"{description} exceeds the JSON nesting limit") from exc


def _create_settings_output(destination, rendered):
    """Create a private output through checked ancestors; never clobber a file."""
    from .core import HomeError
    from .hermes_import import _open_dir
    from .publication import publish_file

    destination = destination.expanduser().absolute()
    if len(rendered.encode("utf-8")) > 8 * 1024 * 1024:
        raise HomeError("settings plan/profile output exceeds the transfer size limit")
    parent_fd, chain = _open_dir(destination.parent)
    try:
        rebound, current_chain = _open_dir(destination.parent)
        os.close(rebound)
        if current_chain != chain:
            raise HomeError("settings output directory changed before publication")
        publish_file(parent_fd, destination.name, rendered)
        rebound, current_chain = _open_dir(destination.parent)
        os.close(rebound)
        if current_chain != chain:
            raise HomeError(
                "settings output was published but its directory changed; inspect it before retrying"
            )
    finally:
        os.close(parent_fd)


def _settings_main(args):
    """Run settings commands while importing the optional engine lazily."""
    import importlib

    engine = importlib.import_module(".settings", package=__package__)
    command = args.settings_command
    home = getattr(args, "home", None)
    version = getattr(args, "version", None)
    runtime = getattr(args, "runtime", None)

    def load_json(text, description):
        return _settings_json(text, description)

    def read_json(path, description):
        from .native_config import _read

        text = _read(path.expanduser().absolute(), max_bytes=8 * 1024 * 1024)
        if text is None:
            raise ValueError(f"{description} file does not exist")
        return load_json(text, description)

    def emit(value, destination=None):
        rendered = (
            json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
        )
        if destination is None:
            print(rendered, end="")
        else:
            _create_settings_output(destination, rendered)

    if command == "catalog":
        result = engine.catalog(runtime, version=version)
    elif command == "inspect":
        result = engine.inspect_settings(
            home, runtime, project=args.project, user_dir=args.user_dir, version=version
        )
    elif command == "get":
        result = engine.get_setting(
            home,
            runtime,
            args.key,
            project=args.project,
            user_dir=args.user_dir,
            version=version,
        )
    elif command == "export":
        emit(engine.export_profile(home, runtime), args.output)
        return 0
    elif command == "apply":
        emit(engine.apply_plan(home, read_json(args.plan_file, "plan")))
        return 0
    elif command == "import":
        plan_result = engine.plan_import(
            home, runtime, read_json(args.profile, "profile"), version=version
        )
        if args.plan_file:
            emit(plan_result, args.plan_file)
        emit(engine.apply_plan(home, plan_result) if args.apply else plan_result)
        return 0
    else:
        if command == "set":
            changes = [
                {
                    "op": "set",
                    "path": args.key,
                    "value": load_json(args.value, "--value"),
                }
            ]
        elif command == "unset":
            changes = [{"op": "unset", "path": args.key}]
        else:
            changes = (
                read_json(args.changes_file, "--changes-file")
                if args.changes_file
                else load_json(args.changes, "--changes")
            )
            if not isinstance(changes, list):
                raise ValueError("--changes must be a JSON array")
        plan_result = engine.plan_changes(home, runtime, changes, version=version)
        if args.plan_file:
            emit(plan_result, args.plan_file)
        emit(engine.apply_plan(home, plan_result) if args.apply else plan_result)
        return 0

    emit(result)
    return 0


def _verify_text(report):
    lines = [f"Home checks (offline): {report['status']}"]
    for status in ("failed", "needs-review"):
        for finding in report["findings"]:
            if finding["status"] == status:
                lines.append(f"{status}: {finding['consequence']} {finding['next_action']}")
    if report["selected_runtime"]:
        lines.append(f"Selected runtime: {report['selected_runtime']} (execution not tested)")
    migration = report.get("openclaw_migration")
    if migration is not None:
        if migration["status"] == "unavailable":
            lines.append("OpenClaw import history: could not be checked.")
        else:
            files = ", ".join(migration["imported_documents"]) or "none"
            lines.append(f"OpenClaw import history: copied documents: {files}")
            lines.append(migration["next_action"])
            omitted = ", ".join(item.replace("-", " ") for item in migration["not_transferred"])
            lines.append(f"Not transferred at import: {omitted}")
    probe = report.get("version_probe")
    if probe is not None:
        lines.append("Version probes (--version only; not live qualification):")
        for result in probe["results"]:
            version = f" {result['installed_version']}" if result["installed_version"] else ""
            reason = f" ({result['reason']})" if result.get("reason") else ""
            lines.append(f"  {result['runtime']}{version}: {result['status']}{reason}")
            if warning := result.get("compatibility_warning"):
                lines.append(f"    {warning}")
    labels = ", ".join(item.replace("-", " ") for item in report["not_verified"])
    lines.append(f"Not tested: {labels}")
    return "\n".join(lines)


def _run_native(client, project, extra):
    previous = None
    dispositions = {}
    try:
        if project is not None:
            # A directory handle can restore even an unlinked cwd on launch failure.
            directory_access = getattr(os, "O_SEARCH", getattr(os, "O_PATH", os.O_RDONLY))
            try:
                previous = os.open(".", directory_access | os.O_DIRECTORY)
            except OSError:
                # Restoration is best effort if the caller cannot open its cwd.
                pass
            try:
                os.chdir(project.expanduser())
                cwd = os.getcwd()
            except (OSError, RuntimeError) as exc:
                print(f"soulsteads: cannot enter native project: {exc}", file=sys.stderr)
                return 1
        # Python ignores these signals on startup. Give the native process the
        # same defaults subprocess would restore, while keeping terminal ownership.
        for name in ("SIGPIPE", "SIGXFZ", "SIGXFSZ"):
            sig = getattr(signal, name, None)
            if sig is not None and signal.getsignal(sig) == signal.SIG_IGN:
                dispositions[sig] = signal.signal(sig, signal.SIG_DFL)
        argv = [client, *extra]
        if project is None:
            os.execvp(client, argv)
        else:
            os.execvpe(client, argv, {**os.environ, "PWD": cwd})
    except FileNotFoundError:
        print(f"soulsteads: cannot find or start native client {client} on PATH", file=sys.stderr)
        return 127
    except OSError as exc:
        print(f"soulsteads: cannot start native client {client}: {exc.strerror}", file=sys.stderr)
        return 126
    finally:
        try:
            for sig, disposition in dispositions.items():
                signal.signal(sig, disposition)
        finally:
            if previous is not None:
                try:
                    os.fchdir(previous)
                except OSError:
                    pass
                finally:
                    os.close(previous)


def main(argv=None):
    raw = list(sys.argv[1:] if argv is None else argv)
    extra = []
    if "--" in raw:
        separator = raw.index("--")
        raw, extra = raw[:separator], raw[separator + 1 :]
    command_parser = parser()
    args = command_parser.parse_args(raw)
    if extra and args.command not in {"run", "run-native"}:
        command_parser.error("runtime arguments after -- are only supported by run and run-native")
    if args.command == "run-native":
        return _run_native(args.client, args.project, extra)
    from . import core

    try:
        if args.command == "vault":
            from . import vault

            home = agent_path(args.agent, args.agents_dir).absolute()
            core.load(home)
            if args.vault_command == "set":
                vault.validate_alias(args.alias)
                if args.login:
                    vault.set_login(home, args.alias, vault.read_login(args.stdin))
                else:
                    vault.set_value(home, args.alias, vault.read_input(args.stdin))
            elif args.vault_command == "delete":
                vault.delete_value(home, args.alias)
            else:
                print(json.dumps(vault.list_aliases(home)))
            return 0
        if args.command == "settings":
            return _settings_main(args)
        if args.command == "import-hermes":
            from .hermes_import import import_profile, inspect_source, review_import

            if args.preview_link and args.profile is None:
                raise core.HomeError("link preview requires an explicit --profile")
            if args.preview_link and (args.path or args.include_secrets or args.allow_partial):
                raise core.HomeError("link preview cannot use import destination, secret, or partial import options")
            profile = args.profile if args.profile is not None else "default"
            options = {
                "workspace": args.workspace,
                "platform": args.platform,
                "include_secrets": args.include_secrets,
            }
            if args.apply or args.apply_reviewed is not None or args.review:
                if args.apply_reviewed is not None:
                    options["reviewed_plan"] = args.apply_reviewed
                operation = review_import if args.review else import_profile
                report = operation(
                    args.name,
                    args.source,
                    profile,
                    args.runtime,
                    path=args.path,
                    base=args.agents_dir,
                    allow_partial=args.allow_partial,
                    **options,
                )
            else:
                report = inspect_source(
                    args.name, args.source, profile, args.runtime,
                    preview_link=args.preview_link, **options,
                )
            print(json.dumps(report, indent=2))
            if args.preview_link and report["link"]["blocking_capabilities"]:
                return 1
        elif args.command == "run-hermes":
            from .hermes_launch import TerminalTermination, launch, review

            if args.app_server and (args.session or args.prompt_file is not None or args.json_events):
                raise core.HomeError("app-server mode uses native stdio and cannot take terminal or task options")
            if args.prompt_file and not args.launch:
                raise core.HomeError("prompt file requires an approved one-shot launch")
            if args.json_events and not (args.launch or args.session):
                raise core.HomeError("JSON events require an approved launch or terminal session")
            select = partial(
                review, args.name, args.source, args.profile, args.workspace, args.codex_home,
                model=args.model, include_memory=args.include_memory,
                mcp_config=args.mcp_config, deny_read=args.deny_read,
                use_https_proxy=args.use_https_proxy,
                restriction=args.restriction, additional_write_root=args.additional_write_root,
                app_server=args.app_server,
            )
            if args.session:
                from .hermes_session import run_session

                return run_session(
                    select,
                    {
                        "profile": args.profile,
                        "source": str(args.source),
                        "workspace": str(args.workspace),
                        "account_reference": str(args.codex_home),
                        "model": args.model,
                        "restriction": args.restriction,
                        "additional_write_root": (
                            str(args.additional_write_root) if args.additional_write_root is not None else None
                        ),
                    },
                    json_events=args.json_events,
                )
            plan = select()
            if args.launch:
                try:
                    return launch(
                        plan, args.launch, prompt_file=args.prompt_file, json_events=args.json_events,
                    )
                except TerminalTermination as exc:
                    return exc.status
            report, _ = plan
            print(json.dumps(report, indent=2))
            return int(bool(report["link"]["blocking_capabilities"]))
        elif args.command == "import-openclaw":
            from .openclaw_import import import_workspace, inspect_workspace

            selection = (args.name, args.workspace, args.runtime)
            options = {"include_memory": args.include_memory, "skills": args.skill}
            if args.apply:
                report = import_workspace(
                    *selection, path=args.path, base=args.agents_dir, **options
                )
            else:
                report = inspect_workspace(*selection, **options)
            print(json.dumps(report, indent=2))
        elif args.command == "sync":
            from .source_sync import sync_home

            is_hermes = args.source_kind == "hermes"
            report = sync_home(
                agent_path(args.agent, args.agents_dir),
                args.source_kind,
                args.source if is_hermes else args.workspace,
                workspace=args.workspace if is_hermes else None,
                profile=args.profile if is_hermes else "default",
                files=args.file,
                include_memory=args.include_memory,
                skills=args.skill,
                apply=args.apply,
            )
            print(json.dumps(report, indent=2))
        elif args.command == "memory-hook":
            from .memory_hooks import main as memory_hook

            return memory_hook(args.runtime, args.event)
        elif args.command == "capabilities":
            from .capabilities import report

            print(json.dumps(report(args.runtime, args.probe_versions), indent=2))
        elif args.command == "verify":
            from .verification import verify_home

            report = verify_home(
                agent_path(args.agent, args.agents_dir),
                args.probe_versions,
                check_credentials=not args.no_credential_check,
            )
            print(_verify_text(report) if args.format == "text" else json.dumps(report, indent=2))
            return 1 if report["status"] == "failed" else 0
        elif args.command == "create":
            print(
                core.create(
                    args.name,
                    args.runtime,
                    path=args.path,
                    base=args.agents_dir,
                    with_skills=not args.no_skills,
                    learning=_learning_policy(args)
                    if args.learning or args.learning_skill
                    else None,
                )
            )
        elif args.command == "config":
            home = agent_path(args.agent, args.agents_dir).absolute()
            if args.hindsight_token_env and not args.hindsight_url:
                raise core.HomeError("--hindsight-token-env requires --hindsight-url")
            if (
                args.sync
                or args.shared_json is not None
                or args.hindsight_url
                or args.no_hindsight
                or args.learning
                or args.learning_skill
                or args.hindsight_recall is not None
                or args.hindsight_retain is not None
                or args.hindsight_policy_json is not None
            ):
                from .native_config import UNSET, sync

                learning = (
                    _learning_policy(args)
                    if args.learning or args.learning_skill
                    else UNSET
                )
                hindsight = UNSET
                if args.hindsight_url:
                    hindsight = {
                        "url": args.hindsight_url,
                        "token_env": args.hindsight_token_env or "HINDSIGHT_API_TOKEN",
                    }
                elif args.no_hindsight:
                    hindsight = None
                sync(
                    home,
                    args.runtime,
                    hindsight=hindsight,
                    shared_settings=_settings_json(args.shared_json, "shared settings") if args.shared_json is not None else UNSET,
                    selected_only=args.shared_json is not None,
                    learning=learning,
                    recall=args.hindsight_recall
                    if args.hindsight_recall is not None
                    else UNSET,
                    retain=args.hindsight_retain
                    if args.hindsight_retain is not None
                    else UNSET,
                    hindsight_policy=_settings_json(
                        args.hindsight_policy_json, "Hindsight policy"
                    )
                    if args.hindsight_policy_json is not None
                    else UNSET,
                )
            elif args.runtime:
                core.configure(home, args.runtime)
            manifest = core.load(home)
            if args.hindsight_status or args.hindsight_policy_json is not None:
                from .memory_automation import settings_report

                manifest = settings_report(manifest)
            print(json.dumps(manifest, indent=2))
        elif args.command == "commit":
            print(
                core.commit(
                    agent_path(args.agent, args.agents_dir),
                    args.message,
                    workspace_files=args.workspace_file,
                )
            )
        elif args.command == "revert":
            print(core.revert(agent_path(args.agent, args.agents_dir), args.revision))
        elif args.command == "run":
            home = agent_path(args.agent, args.agents_dir).absolute()
            runtime = core.load(home)["runtime"]
            bindings, credentials = {}, {}
            if args.credential:
                from . import vault

                bindings = vault.parse_bindings(args.credential, os.environ)
                if not args.dry_run:
                    credentials = vault.resolve_environment(home, bindings)
            if not args.dry_run:
                from .native_config import sync
                sync(home, selected_only=True)
            if args.project is not None:
                from .launch import prepare_launch

                launch = prepare_launch(
                    home,
                    runtime,
                    args.project,
                    extra,
                    allow_context_in_argv=args.allow_context_in_argv,
                    preview=args.dry_run,
                )
            elif runtime == "soulsteads":
                from .native_harness import launch_argv

                launch = {"cwd": str(home), "argv": launch_argv(home, extra, create=not args.dry_run)}
            else:
                launch = {"cwd": str(home), "argv": [runtime, *extra]}
            if runtime == "codex":
                from .shared import codex_overrides
                overrides = codex_overrides(core.load(home))
                # Codex exec has its own override parser; top-level overrides
                # are not inherited by exec in supported native versions.
                insert_at = len(launch["argv"]) - len(extra) + 1 if extra and extra[0] in {"exec", "e"} else 1
                launch["argv"][insert_at:insert_at] = overrides
                if launch.get("private_argv_indices"):
                    launch["private_argv_indices"] = [i + len(overrides) if i >= insert_at else i for i in launch["private_argv_indices"]]
            try:
                if args.dry_run:
                    displayed = dict(launch)
                    if bindings:
                        displayed["credential_environment"] = list(bindings)
                    if launch.get("private_argv_indices"):
                        displayed["argv"] = list(launch["argv"])
                        for index in launch["private_argv_indices"]:
                            displayed["argv"][index] = "[PRIVATE HOME CONTEXT REDACTED]"
                        displayed["private_context_redacted"] = True
                    print(json.dumps(displayed))
                else:
                    environment = os.environ.copy()
                    overrides = dict(launch.get("env", {}))
                    if credentials.keys() & (environment.keys() | overrides.keys()):
                        raise core.HomeError("credential mapping conflicts with the runtime environment")
                    if "OPENCODE_CONFIG_CONTENT" in overrides and environment.get(
                        "OPENCODE_CONFIG_CONTENT"
                    ):
                        from .project_adapters.opencode import merge_inline_config

                        overrides["OPENCODE_CONFIG_CONTENT"] = merge_inline_config(
                            environment["OPENCODE_CONFIG_CONTENT"],
                            overrides["OPENCODE_CONFIG_CONTENT"],
                        )
                    environment.update(overrides)
                    environment.update(credentials)
                    # Tools such as OpenCode resolve their project from $PWD, which a
                    # subprocess cwd change does not update; a stale value would load
                    # the caller's directory instead of the Home or project.
                    environment["PWD"] = str(launch["cwd"])
                    return subprocess.run(
                        launch["argv"],
                        check=False,
                        cwd=launch["cwd"],
                        env=environment,
                    ).returncode
            finally:
                close = getattr(launch, "close", None)
                if close is not None:
                    close()
        elif args.command == "skill" and args.skill_command in {"review", "learn"}:
            from .skill_review import MAX_PROPOSAL_BYTES, review

            raw = sys.stdin.buffer.read(MAX_PROPOSAL_BYTES + 1)
            if len(raw) > MAX_PROPOSAL_BYTES:
                raise ValueError("skill proposal exceeds 64 KiB")
            proposal = _settings_json(raw.decode("utf-8"), "skill proposal")
            home = agent_path(args.agent, args.agents_dir)
            if args.skill_command == "learn":
                from .skillstore import learn

                report = learn(home, args.name, proposal)
            else:
                report = review(home, args.name, proposal, apply=args.apply)
            print(json.dumps(report, indent=2))
        elif args.command == "skill" and args.skill_command in {"bind", "adopt"}:
            from . import skillstore

            home = agent_path(args.agent, args.agents_dir)
            if args.skill_command == "bind":
                if args.off and (
                    args.version
                    or args.actor
                    or args.token_env
                    or args.no_auto_submit
                    or args.reviewer_actor
                    or args.reviewer_token_env
                ):
                    raise ValueError("--off takes no other binding options")
                if not args.off and not (args.version and args.actor):
                    raise ValueError("--store requires --version and --actor")
                report = skillstore.bind(
                    home,
                    args.name,
                    args.version,
                    store=args.store,
                    actor=args.actor,
                    token_env=args.token_env,
                    auto_submit=not args.no_auto_submit,
                    reviewer_actor=args.reviewer_actor,
                    reviewer_token_env=args.reviewer_token_env,
                )
            else:
                report = skillstore.adopt(home, args.name, args.version, apply=args.apply)
            print(json.dumps(report, indent=2))
        elif args.command == "skill":
            home = agent_path(args.agent, args.agents_dir)
            if args.skill_command == "install":
                print(core.install_skill(home, args.source.expanduser()))
            else:
                from . import skill_drafts

                if args.skill_command == "propose":
                    draft = skill_drafts.propose(
                        home, args.name, args.candidate, args.reason
                    )
                elif args.skill_command == "show":
                    draft = skill_drafts.show(home, args.draft_id)
                elif args.skill_command == "apply":
                    draft = skill_drafts.apply(home, args.draft_id)
                elif args.skill_command == "reject":
                    draft = skill_drafts.reject(home, args.draft_id)
                else:
                    draft = skill_drafts.undo(home, args.draft_id)
                print(json.dumps(draft, indent=2))
        elif args.command == "log":
            print(core.history(agent_path(args.agent, args.agents_dir)), end="")
        return 0
    except KeyboardInterrupt:
        return 130
    except (core.HomeError, OSError, ValueError) as exc:
        print(f"soulsteads: {exc}", file=sys.stderr)
        return 1
