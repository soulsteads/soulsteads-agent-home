# Agent Home guides

**[Agent Home](../README.md)** / [Start here](../README.md#get-started)

Agent Home keeps your agent's identity, instructions, memory and skills in a portable local Git repository. It prepares native files for the harness you choose, but that harness still owns model execution, authentication and permissions.

## Create a home or bring one over

| I want to… | Start with |
| --- | --- |
| Install the CLI and try a real example | [Install, use and recover a standalone Home](installation.md) |
| Create an agent, edit it, launch it or restore tracked files | [Core Home workflow](home-workflow.md) |
| Choose or configure a native harness | [Native harness configuration](runtimes.md) |
| Bring over a Hermes profile | [Import a Hermes agent](hermes-import.md) |
| Bring over an OpenClaw workspace | [Import an OpenClaw workspace](openclaw-import.md) |
| Update an existing Home from either source | [Sync documents and selected skills](source-sync.md) |
| Work from a private source CLI | [Advanced usage](advanced-usage.md) |

## Connections and reference

- [Native harness settings](settings.md) and [canonical shared settings](shared-settings.md) explain which settings are portable and which stay native.
- [Agent credential vault](credential-vault.md) keeps explicit credentials out of tracked files.
- [Review changes to a local skill](skill-review.md) before applying them.
- [Native Agent Home plugins](native-plugins.md) provide an opt-in status skill.
- [Optional native OpenCode v2 plugins](opencode-v2-plugins.md) and [pinned upstream Hindsight integration](../integrations/hindsight-opencode/README.md) describe separate optional integrations.

## Architecture and verification

- [Agent Home architecture](ARCHITECTURE.md): canonical files, native projections and ownership boundaries.
- [Native compatibility and release limits](native-acceptance.md): what specific runtime versions actually demonstrated, and what still requires testing.
- [Native-file publication contract](publication-contract.md): understand atomic-per-file publication, conflict handling and recovery before editing an active Home.

These guides cover current source. Released builds may differ; see the [published releases](https://github.com/soulsteads/soulsteads-agent-home/releases). A passing offline Home check does not prove a model account works, a runtime loaded every setting, or a migrated agent resumed its session.
