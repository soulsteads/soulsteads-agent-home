# Sync documents into an existing Agent Home

`soulsteads sync` copies selected Markdown documents **one way** from a local
Hermes profile or OpenClaw workspace into an existing Soulsteads Agent Home.
It does not create a Home, run an agent, or keep the two agents in sync in the
background. Use [import-hermes](hermes-import.md) or
[import-openclaw](openclaw-import.md) to create a new Home instead.

## Preview and apply

Pass the existing Home's name or path. For Hermes, point `--source` at its
parent home and choose a [profile](https://hermes-agent.nousresearch.com/docs/user-guide/profiles)
(the default is `default`). For OpenClaw, pass the specific agent's
[workspace](https://docs.openclaw.ai/concepts/agent-workspace), not the OpenClaw
config directory. For example:

```sh
soulsteads sync hermes helper --source "$HOME/.hermes" --profile research
soulsteads sync openclaw helper --workspace /path/to/openclaw-workspace
```

The preview lists documents as `create`, `update`, `unchanged`, `missing`, or
`disabled`. It prints neither document contents nor absolute paths. For each
`update`, the entire destination document will be replaced, not merged. Review
both versions before applying, or narrow the selection with `--file SOUL.md`
(repeat `--file` to select more documents).

Run the same command with `--apply PLAN_ID`, substituting the `plan_id` from the
preview. If the selected content or destination no longer matches, preview again.
Apply requires a clean Git worktree when there are changes to write. Stop agents
and editors that might write to either directory before applying.

After applying, review the Home's unstaged Git diff. Run `soulsteads commit helper`
if you want to keep the changes in local history. Sync never stages,
commits, or pushes. Each file is written atomically, but a multi-file sync is
not a transaction. If sync reports that a file may have changed before it
stopped, inspect the unstaged diff before retrying. If the selected runtime uses
generated context files, use `soulsteads config helper --sync` when you are ready
to refresh them.

## What transfers

- `AGENTS.md`, `SOUL.md`, and `USER.md` are selected by default. Synced
  `AGENTS.md` is prefixed with the same Home startup instructions used by import.
- Curated `MEMORY.md` requires `--include-memory` for either source, including
  when you select it explicitly. Review private instructions and memory before
  applying or committing them.
- For Hermes, `memories/USER.md` and `memories/MEMORY.md` take precedence over
  profile-root copies. An explicit `--workspace` provides a fallback for absent
  profile-root documents other than `MEMORY.md`. Sync honors Hermes's memory
  and user-profile disable settings. Reading those settings from `config.yaml`
  requires the optional `soulsteads[hermes]` extra; OpenClaw sync does not.
- Missing or disabled documents never delete or clear destination files.
- Skills, runtime configuration, credentials, sessions, daily memory,
  external memory stores, and messaging ownership do not transfer. Neither
  source is modified, and the destination's runtime selection is unchanged.
