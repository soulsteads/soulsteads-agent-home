# Import an OpenClaw workspace

**[Agent Home](../README.md)**  /  [All guides](guide.md)

Copy portable files from one explicitly chosen local OpenClaw workspace into a **new private** Agent Home. If OpenClaw has multiple agents, identify the intended agent's workspace yourself first. Home does not read `openclaw.json`, resolve an agent ID, or follow configured paths. See [OpenClaw's workspace guide](https://docs.openclaw.ai/concepts/agent-workspace).

## Inspect the workspace

```sh
soulsteads import-openclaw helper \
  --workspace /path/to/authorized-workspace \
  --runtime opencode --path "$HOME/agents/helper"
```

Inspection is the default. It reports selected files and skills, fixed categories left behind, and no activation claim. It does not print document bodies or source paths. Names can still be private metadata. Review the actual source content before applying: imported documents and skills will be tracked in the **new Home's local Git history**, and the importer cannot tell whether a document contains a secret or source-specific instructions.

## Decide what to transfer

- `SOUL.md`, `AGENTS.md`, and `USER.md` are selected when present. The importer wraps `AGENTS.md` with Home instructions and preserves the original in the ignored private receipt directory.
- Add `--include-memory` to select the root `MEMORY.md`. It becomes a local Home document, not a Hindsight upload. `IDENTITY.md` and daily memory logs stay behind.
- Add `--skill example-skill`, repeating the flag for each skill you want from `skills/<name>/`. The directory and frontmatter names must match. The importer normalizes portable frontmatter and copies the Markdown body and supporting files without executing them. Recognized credential files, caches, logs, sessions and other runtime paths are skipped at any depth. OpenClaw-specific metadata, nested skills, remaining hidden paths and links in the portable tree are refused. Skill import uses the optional PyYAML dependency. Install `soulsteads[hermes]` in an isolated tool environment when importing skills.
- Other skill roots, models, provider credentials, MCP servers, plugins, permissions, sessions, messaging bindings, schedules, and external memory stay with the source. This command does not verify feature parity or run either agent.

## Apply and verify

Repeat the inspected command with `--apply` to create the Home. Apply reads the source again, so keep the selected files unchanged between inspection and apply. Apply supports Linux and macOS on filesystems with exclusive rename. Choose a fresh destination outside the source workspace. Linux checks also reject bind-mounted aliases of the workspace. Provenance is stored under `.runtime/openclaw/` (ignored by Git). Run `soulsteads verify /path/to/new-home` and review native instructions, skills, permissions, and authentication before starting a session. A live handoff is a separate operation.

For a short checklist, run `soulsteads verify /path/to/new-home --format text`.
It separates current offline checks from the documents and exclusions recorded
at import. It does not reopen the source, check model access, or launch the agent.
JSON remains the default for scripts. If the import history cannot be read, the
report does not infer that the original setup was transferred.
