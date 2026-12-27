# Advanced Agent Home usage

[Back to the project overview](../README.md)

Use this guide when you want to test a source checkout without replacing your installed release, inspect a Hermes profile, or start a native agent client in your own project.

### Set up the source CLI

With Python 3.11 or newer and [uv](https://docs.astral.sh/uv/) installed, run
these commands from a checkout of this repository:

```sh
source_env="$HOME/.local/share/soulsteads-source/venv"
uv venv --allow-existing "$source_env"
uv pip install --python "$source_env/bin/python" '.[hermes]'
source_cli="$source_env/bin/soulsteads"
"$source_cli" --version
```

Use `"$source_cli"` for the source examples below and in place of `soulsteads`
when following their linked guides. In a new shell, set
`source_cli="$HOME/.local/share/soulsteads-source/venv/bin/soulsteads"` again.
To use the quickstart release, call its original launcher, usually
`"$HOME/.soulsteads/bin/soulsteads"`.

### Review a Hermes import

With the source CLI installed, review one explicitly selected profile before
creating an independent Home:

```sh
"$source_cli" import-hermes helper --source "$HOME/.hermes" --profile helper \
  --runtime opencode --path "$HOME/agents/helper" --review
```

To apply the reviewed selection, replace `--review` with
`--apply-reviewed PLAN_ID` using the report's `plan_id`. Review again after
changing the inputs or destination. Incomplete selections require
`--allow-partial` on both commands. A reviewed import keeps a redacted
receipt in ignored private storage. Raw native configuration and credentials
stay with Hermes. Review identity, memory and skills for sensitive content
before they enter the new Home's Git history.
[Reviewed import and immediate apply options](../docs/hermes-import.md#apply-only-after-review)

For a fresh Codex session that reads the selected Hermes profile in place,
[review and launch a terminal link](../docs/hermes-import.md#keep-one-link-active-in-your-terminal).
The link lasts for that terminal session. Creating a Git Home is a separate
step.

### Launch an installed client directly

Use `run-native` to start Pi, OpenCode or Codex with its own project
instructions, account, settings and sessions. An ordinary project works without
an Agent Home profile:

```sh
"$source_cli" run-native pi --project /path/to/project
"$source_cli" run-native opencode -- --help
"$source_cli" run-native codex -- resume SESSION_ID
```

The current directory is the default. Put native options and subcommands after
`--`. An absolute `--project` also works if the shell's original directory
was removed. Use `"$source_cli" run helper` to start a managed session
with an existing Home. [Direct launch and refresh](../docs/runtimes.md#direct-launch-and-refresh)
