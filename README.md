<p align="center">
  <img src="assets/banner.svg" alt="Soulsteads Agent Home" width="720" />
</p>

# Soulsteads Agent Home

Define an agent once in local, Git-backed Markdown, then prepare native configuration for OpenCode, Pi, Codex, or Claude Code. Your selected harness remains responsible for execution, sessions, tools, permissions, authentication, and any global configuration it loads.

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache%202.0-blue" alt="License: Apache 2.0" /></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-informational?logo=python" alt="Python 3.11 or newer" />
  <img src="https://img.shields.io/badge/storage-local%20Git-38bdf8" alt="Storage: local Git" />
</p>

## Why Agent Home?

Agent Home keeps a portable definition—identity, instructions, curated memory, and skills—in files you can inspect, edit, and version. It creates one standalone local Git repository and projects that definition into native harness files; it is not an agent runtime, hosted account, gateway, scheduler, or chat service.

## Get started

From a source checkout with Python 3.11+, Git, and [uv](https://docs.astral.sh/uv/), create a disposable Home and inspect the launch before running it:

```sh
uv tool install .
soulsteads create helper --runtime opencode --path "$HOME/agent-home-example"
soulsteads verify "$HOME/agent-home-example"
soulsteads run "$HOME/agent-home-example" --dry-run
```

Install and authenticate OpenCode separately, then run `soulsteads run "$HOME/agent-home-example"` or start the harness directly from the Home root. Choose `pi`, `codex`, or `claude` for another supported harness. For a reviewed wheel or source archive, checksum verification, and recovery, use the [standalone installation guide](docs/installation.md).

### Debian package

Public release assets are source and wheel packages with `SHA256SUMS`; they do not include a Debian package. Build the optional inert Debian package from a clean checkout as described in the [installation guide](docs/installation.md#debian-package).

## Create an agent

### What’s in a Home?

A new Home has canonical `SOUL.md`, `USER.md`, `AGENTS.md`, and `MEMORY.md`, one portable `skills/` tree, generated native files, and an initial local commit. The [core Home workflow](docs/home-workflow.md) covers layout, private file modes, creation restrictions, editing, refresh, and direct launch.

## Import from Hermes

Inspect a selected local Hermes profile before applying an import. Imports create a new private Home but do not transfer sessions, schedules, messaging ownership, OAuth credentials, or runtime activation. Follow the [Hermes import guide](docs/hermes-import.md).

## Import from OpenClaw

Inspect one explicitly selected workspace, then apply only the reviewed selection. Sessions, credentials, gateway settings, integrations, schedules, and external memory remain with OpenClaw. Follow the [OpenClaw import guide](docs/openclaw-import.md).

## Configure and launch

After changing canonical Markdown, run `soulsteads config <home> --sync`, review the diff, and start a fresh native session. Separate-project launch, optional Hindsight tools, learning, and exact adapter behavior are documented in the [runtime guide](docs/runtimes.md).

- <a id="canonical-shared-settings"></a>[Canonical shared settings](docs/shared-settings.md): portable model, provider, MCP, and limited permission intent.
- <a id="native-harness-settings"></a>[Native harness settings](docs/settings.md): inspect, plan, and apply Home-local changes.
- <a id="optional-hindsight-memory-tools"></a>[Optional Hindsight memory tools](docs/runtimes.md#explicit-hindsight-tools): explicit configuration and opt-in automation.
- <a id="skill-improvement"></a>[Skill improvement](docs/runtimes.md#learning-configuration): proposals and narrowly scoped changes.
- <a id="inspect-adapter-capabilities"></a>[Inspect adapter capabilities](docs/runtimes.md#capability-matrix): supported mappings and qualification limits.

## Track and restore

`soulsteads commit`, `log`, and `revert` record and restore only the Home's narrow tracked allowlist. Restore creates a new commit rather than resetting history; ignored workspace output, credentials, and runtime state need separate recovery. See the [core Home workflow](docs/home-workflow.md#track-and-restore).

## Optional: reach your agent from chat

[Soulsteads Agent Messaging](https://github.com/soulsteads/soulsteads-agent-messaging) is a separate project for chat connections. Installing Agent Home does not install, configure, or start messaging services, and the projects do not share credentials automatically.

## Know before you start

> [!CAUTION]
> Agent Home is not a sandbox or secret scanner. Review imported files and third-party skills before running an agent or sharing a Home.

- Keep secrets out of tracked Markdown, skills, and native configuration. Ignored files are not encrypted.
- Runtime behavior and native support vary by harness and version. `verify` is offline structural checking, not proof of a successful runtime session.
- A Home does not install a runtime, grant native trust, change global settings, or isolate a runtime from its normal machine access.

## More documentation

- <a name="install-a-skill"></a>[Core Home workflow](docs/home-workflow.md): create, refresh, launch, track, restore, and [install local skills](docs/home-workflow.md#install-and-improve-skills).
- [Runtime adapters and limits](docs/runtimes.md) and [native acceptance](docs/native-acceptance.md).
- [Native settings](docs/settings.md) and [canonical shared settings](docs/shared-settings.md).
- [Credential vault](docs/credential-vault.md) and [reviewed skill changes](docs/skill-review.md).
- [Architecture](docs/ARCHITECTURE.md) and [optional native plugins](docs/native-plugins.md).

## Development

Repository rules and the local test command are in [AGENTS.md](AGENTS.md). Use disposable Homes and do not put personal agent files, credentials, or sessions in this repository.

## License

Licensed under the [Apache License, Version 2.0](LICENSE). See [NOTICE](NOTICE) for copyright attribution.
