"""Argument parsing and execution for the settings subcommands."""

import json
import os
from pathlib import Path

from .cli_json import parse_json
from .paths import agents_dir
from .runtimes import RUNTIMES


def add_commands(commands):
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
        settings_scope(command)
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
    settings_scope(apply, runtime=False)
    apply.add_argument("--plan-file", type=Path, required=True)

    export = settings_commands.add_parser(
        "export", help="Export a portable redacted settings profile"
    )
    settings_scope(export)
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


def run(args):
    """Run settings commands while importing the optional engine lazily."""
    import importlib

    engine = importlib.import_module(".settings", package=__package__)

    command = args.settings_command
    home = getattr(args, "home", None)
    version = getattr(args, "version", None)
    runtime = getattr(args, "runtime", None)

    def read_json(path, description):
        from .native_config import _read

        text = _read(path.expanduser().absolute(), max_bytes=8 * 1024 * 1024)
        if text is None:
            raise ValueError(f"{description} file does not exist")
        return parse_json(text, description)

    def emit(value, destination=None):
        rendered = (
            json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
        )
        if destination is None:
            print(rendered, end="")
        else:
            _create_settings_output(destination, rendered)

    def emit_plan(plan):
        if args.plan_file:
            emit(plan, args.plan_file)
        emit(engine.apply_plan(home, plan) if args.apply else plan)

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
        emit_plan(plan_result)
        return 0
    else:
        if command == "set":
            changes = [
                {
                    "op": "set",
                    "path": args.key,
                    "value": parse_json(args.value, "--value"),
                }
            ]
        elif command == "unset":
            changes = [{"op": "unset", "path": args.key}]
        else:
            changes = (
                read_json(args.changes_file, "--changes-file")
                if args.changes_file
                else parse_json(args.changes, "--changes")
            )
            if not isinstance(changes, list):
                raise ValueError("--changes must be a JSON array")
        plan_result = engine.plan_changes(home, runtime, changes, version=version)
        emit_plan(plan_result)
        return 0

    emit(result)
    return 0
