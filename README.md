# Soulsteads Agent Home

![Agent Home: Keep your agent portable](assets/masthead.svg)

**Give your agent a home you own.** Keep its instructions, skills, and the notes you want it to remember in files you can read and edit. Use them with OpenCode, Pi, Codex, or Claude Code without rebuilding your setup from scratch.

[Get started](#get-started) · [Bring an existing agent](#import-from-hermes) · [All guides](docs/guide.md)

[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE)
[![GitHub Actions checks](https://github.com/soulsteads/soulsteads-agent-home/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/soulsteads/soulsteads-agent-home/actions/workflows/test.yml)

<a id="what-you-can-do"></a>

## Why Agent Home?

- **Make it yours.** Give a coding helper your review checklist, or teach a research agent how you want sources cited. Edit the files yourself whenever your preferences change.
- **Keep your setup when you switch tools.** Agent Home prepares the files each supported tool expects. Sign-ins and past chats stay with the tool you used.
- <a id="track-and-restore"></a>**Undo a change that didn’t work out.** Save checkpoints in local Git and restore earlier instructions or skills without rewriting history. [See what gets saved](docs/home-workflow.md#track-and-restore).

Each Home is a folder on your machine. There’s no Agent Home account or service to run. Your chosen agent tool still runs the sessions and controls permissions.

<a id="try-it"></a>

## Get started

Run this in Bash. You don’t need to clone the repo:

```bash
(set -o pipefail; curl -fsSL https://raw.githubusercontent.com/soulsteads/soulsteads-agent-home/main/install.sh | bash)
```

The installer sets up the `soulsteads` command and prints the path to a temporary example. To create a Home you’ll keep, run:

```bash
soulsteads create helper --runtime opencode
```

Edit `SOUL.md` in `~/.soulsteads/agents/helper` to give your agent a role. Once OpenCode is installed and signed in, start it with `soulsteads run helper`.

The quickstart installs the pinned v0.3.0 release. The reviewed Hermes import
and link, direct native launch, and skill draft rejection below use this
repository's current CLI. [Set up the source CLI](#set-up-the-source-cli).

<a id="create-an-agent"></a>
[What you’ll need and other ways to install](docs/installation.md) · [Create, edit, and launch a Home](docs/home-workflow.md)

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
`"$HOME/.local/bin/soulsteads"`.

### What’s in a Home?

- `USER.md`: a blank profile for your preferences and how you like to work.
- `SOUL.md`: an editable starting point for your agent’s identity and behavior.
- `AGENTS.md`: instructions that tell the agent what to read and how to work.
- `MEMORY.md`: a blank notebook for things you want the agent to remember across sessions.
- `workspace/`: a place for task inputs and outputs. The source CLI can [track selected files](docs/home-workflow.md#track-and-restore) in local Git history.
- `skills/`: one shared place for skills, with optional starter skills.
- `soulsteads.json`: the Home’s name, default agent tool, and settings bookkeeping.
- `LEARNING.md`: tells the agent whether to suggest or make skill changes. Learning starts off.

A new Home also includes native configuration files for all four supported tools and a first local Git commit.

<a id="import-from-hermes"></a><a id="import-from-openclaw"></a><a id="sync-into-an-existing-home"></a>

## Bring an existing agent

Already using [Hermes](docs/hermes-import.md) or [OpenClaw](docs/openclaw-import.md)? Preview which instructions, notes, and local skills can come over before you import. Sessions and live integrations stay behind. You can also [preview updates to an existing Home](docs/source-sync.md).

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
[Reviewed import and immediate apply options](docs/hermes-import.md#apply-only-after-review)

For a fresh Codex session that reads the selected Hermes profile in place,
[review and launch a terminal link](docs/hermes-import.md#keep-one-link-active-in-your-terminal).
The link lasts for that terminal session. Creating a Git Home is a separate
step.

<a id="guides"></a><a id="more-documentation"></a>

## Next steps

- <a id="install-a-skill"></a><a id="skill-improvement"></a>[Install skills](docs/home-workflow.md#install-and-improve-skills) or [review, apply or reject a proposed change](docs/skill-review.md).
- <a id="canonical-shared-settings"></a><a id="native-harness-settings"></a><a id="optional-hindsight-memory-tools"></a><a id="inspect-adapter-capabilities"></a>[Configure your agent tool](docs/runtimes.md), or see [all guides](docs/guide.md).
- <a id="optional-reach-your-agent-from-chat"></a>[Reach your agent from chat](https://github.com/soulsteads/soulsteads-agent-messaging) with the separate, optional Agent Messaging project.

<a id="configure-and-launch"></a>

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
with an existing Home. [Direct launch and refresh](docs/runtimes.md#direct-launch-and-refresh)

<a id="know-before-you-start"></a>
Keep secrets out of tracked files, and review imports and third-party skills before using them. [Safety and privacy](docs/home-workflow.md#safety-and-privacy) explains what stays local and what your agent tool can still access.

<a id="debian-package"></a><a id="development"></a>
[Debian packaging](docs/installation.md#debian-package) · [Development](docs/home-workflow.md#development)

## License

[Apache 2.0](LICENSE). See [NOTICE](NOTICE) for attribution.
