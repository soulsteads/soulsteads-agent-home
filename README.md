# Soulsteads Agent Home

![Agent Home: Keep your agent portable](assets/masthead.svg)

**Keep your team's agent instructions and skills portable, in files you control.** Give an agent a home containing its instructions, skills, and the notes you want it to remember. Use those files with OpenCode, Pi, Codex, or Claude Code without rebuilding your setup from scratch.

[Get started](#get-started) · [Bring an existing agent](#import-from-hermes) · [All guides](docs/guide.md)

[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE)
[![GitHub Actions checks](https://github.com/soulsteads/soulsteads-agent-home/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/soulsteads/soulsteads-agent-home/actions/workflows/test.yml)

<a id="what-you-can-do"></a>

If you're moving a working setup out of Hermes or OpenClaw, preview the supported imports before changing tools. Keep reusable project instructions separate from the runtime's account, conversation history and live integrations. A team can version its review checklist and share the chosen files, with each agent retaining its own Home and permissions.

*Part of [Soulsteads team agent infrastructure](https://github.com/soulsteads/soulsteads); no companion service is required.*

## Why Agent Home?

- **Make it yours.** Give a coding helper your review checklist, or teach a research agent how you want sources cited. Edit the files yourself whenever your preferences change.
- **Keep your setup when you switch tools.** Agent Home prepares the files each supported tool expects. Sign-ins and past chats stay with the tool you used.
- <a id="track-and-restore"></a>**Undo a change that didn’t work out.** Save checkpoints in local Git and restore earlier instructions or skills without rewriting history. [See what gets saved](docs/home-workflow.md#track-and-restore).

Each Home is a folder on your machine. There’s no Agent Home account or service to run. Your chosen agent tool still runs the sessions and controls permissions.

## Put a Home to work

**Give an assistant a standing brief.** For a research helper, write down which sources you trust, how you want links cited, and what a useful one-page brief looks like. Start the next session with those instructions in place instead of pasting them into every chat.

**Take a familiar setup to another agent tool.** Start with Pi and later try Claude Code. Keep the same writing preferences, reusable checklists, and notes in your Home. Each tool still uses its own account and chat history.

**Experiment without losing a setup that works.** Save your current instructions, try a new review checklist, and keep it only if it helps. If the results get worse, restore the earlier version.

<a id="try-it"></a>

## Get started

With Python 3.11+, Git, `curl`, and [`uv`](https://docs.astral.sh/uv/getting-started/installation/) installed, run this in Bash. No clone or model login needed:

```bash
(set -o pipefail; curl -fsSL https://raw.githubusercontent.com/soulsteads/soulsteads-agent-home/main/install.sh | bash)
```

The installer adds `soulsteads` to your account without creating an example Home. If it prints an `export PATH` command, run that first. Then create your own Home:

```bash
soulsteads create helper --runtime opencode
```

Edit `SOUL.md` in `~/.soulsteads/agents/helper` to give your agent a role. Once OpenCode is installed and signed in, start it with `soulsteads run helper`.

The quickstart installs the pinned v0.4.0 release, matching Homebrew. Run `soulsteads --version` to confirm. This release includes reviewed Hermes imports, direct launch, and rejecting skill drafts. See the [installation guide](docs/installation.md) for optional dependencies needed by runtime-specific features.

<a id="create-an-agent"></a>
[What you’ll need and other ways to install](docs/installation.md) · [Create, edit, and launch a Home](docs/home-workflow.md)

<a name="set-up-the-source-cli"></a>

[Prefer to install from source?](docs/advanced-usage.md#set-up-the-source-cli)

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

<a name="review-a-hermes-import"></a>

[Review what will come over before importing.](docs/advanced-usage.md#review-a-hermes-import)

<a id="guides"></a><a id="more-documentation"></a>

## Next steps

- <a id="install-a-skill"></a><a id="skill-improvement"></a>[Install skills](docs/home-workflow.md#install-and-improve-skills) or [review, apply or reject a proposed change](docs/skill-review.md).
- <a id="canonical-shared-settings"></a><a id="native-harness-settings"></a><a id="optional-hindsight-memory-tools"></a><a id="inspect-adapter-capabilities"></a>[Configure your agent tool](docs/runtimes.md), or see [all guides](docs/guide.md).
- <a id="optional-reach-your-agent-from-chat"></a>[Reach your agent from chat](https://github.com/soulsteads/soulsteads-agent-messaging) with the separate, optional Agent Messaging project.

<a id="configure-and-launch"></a>

<a name="launch-an-installed-client-directly"></a>

[Launch an installed client directly without creating a Home.](docs/advanced-usage.md#launch-an-installed-client-directly)

<a id="know-before-you-start"></a>
Keep secrets out of tracked files, and review imports and third-party skills before using them. [Safety and privacy](docs/home-workflow.md#safety-and-privacy) explains what stays local and what your agent tool can still access.

<a id="debian-package"></a><a id="development"></a>
[Debian packaging](docs/installation.md#debian-package) · [Development](docs/home-workflow.md#development)

## License

[Apache 2.0](LICENSE). See [NOTICE](NOTICE) for attribution.

<!-- Soulsteads project concept and direction: Scott Glover (scottgl@gmail.com). -->
