# Core Home workflow

**[Agent Home](../README.md)**  /  [All guides](guide.md)

Use this guide for the local lifecycle of a new Agent Home: create it, edit its canonical files, refresh native configuration, launch a selected harness, and keep the Home's bounded Git history. For installation from a reviewed artifact, see [installation](installation.md). For adapter-specific behavior and limits, see [native harness configuration](runtimes.md).

Agent Home manages a standalone local Git repository. It does not install a runtime, create an account, authenticate a provider, change global runtime settings, or grant trust. Install and authenticate the selected harness separately.

## Install from source

With Python 3.11+, Git, and [uv](https://docs.astral.sh/uv/) installed, run `UV_TOOL_BIN_DIR="$HOME/.soulsteads/bin" uv tool install .` from a checkout of this repository. For a wheel, source archive, or Debian package, see [installation](installation.md).

## Create a Home

Choose one supported harness and an agent name. The current source default is `~/.soulsteads/home/agents/<name>`. For the published v0.4.0 CLI, specify `--agents-dir "$HOME/.soulsteads/home/agents"` before named-agent commands to use this new directory. Previous profiles are not moved or searched.

```sh
soulsteads create helper --runtime opencode
soulsteads create researcher --runtime pi --path "$HOME/agents/researcher"
soulsteads create reviewer --runtime claude --no-skills
soulsteads create builder --runtime codex
```

Use `--agents-dir /another/parent` before the subcommand to change the default parent. `--path` selects one explicit destination. Creation refuses an existing destination, a symlink destination, and a location inside another Git repository; it does not adopt existing agent files or read credentials.

### Understand the files you own

A new Home contains the following canonical content:

| Path | Purpose |
| --- | --- |
| `SOUL.md` | Generic, editable identity and behavior starter. |
| `USER.md` | Blank profile for the operator to fill in. |
| `AGENTS.md` | Instructions to read the identity, profile, and memory files. |
| `MEMORY.md` | Initially empty, curated durable memory. |
| `skills/` | One portable skill tree, including `starter` and `skill-maintenance` unless `--no-skills` is used. |
| `LEARNING.md` | Learning preferences. Learning is off by default. |
| `workspace/` | Scratch space, ignored except for its placeholder. |
| `soulsteads.json` | Home name, selected launch default, schema, and generated-file ownership hashes. |

### What creation prepares automatically

Native configuration for OpenCode, Pi, Codex, and Claude Code is also prepared, together with an initial local Git commit. New directories are owner-private and generated files are owner-readable only (executable installed skill files retain owner-only execute permission). No Git remote is added. The repository-local identity is `Soulsteads <soulsteads@localhost>`; global Git configuration is not changed.

## Edit, refresh, and launch

Edit canonical Markdown and skills, then refresh generated native configuration before beginning a new session:

```sh
soulsteads config helper --sync
soulsteads verify helper
soulsteads run helper --dry-run
soulsteads run helper
```

By default, `verify` checks the Home's files offline. To check installed
versions, use `soulsteads verify helper --probe-versions --format text`.
This runs the installed harnesses' version commands. It can flag
[OpenCode 2.0.23's instruction-loading issue](runtimes.md#opt-in-version-probe)
even when the file checks pass.

`run` starts the selected runtime from the Home root. You can instead start the installed harness directly from that directory once its native files exist:

```sh
cd "$HOME/.soulsteads/home/agents/helper"
opencode  # or pi, codex, or claude
```

An agent argument can be a registered name or a path. Arguments after `--` are passed to the native runtime without a shell. Use `./helper` for a relative path rather than a name. `config helper --runtime codex` changes the launch default without removing other harnesses' files; use a clean tracked tree and review the resulting change. `config --sync` preserves unrelated supported native settings but refuses conflicting edits to content it owns. It does not reload an active session.

### Work in a separate repository

For a separate project, select it explicitly rather than copying Home files. Project support is adapter-specific. Codex and Claude Code put private Home identity and skill text in process arguments that other local users or process monitors may read. For those adapters, pass `--allow-context-in-argv` only if you accept that exposure; dry-run output redacts private context. Otherwise launch from the Home root.

The OpenCode `helper` from the example above does not need that flag. Preview the project launch first:

```sh
soulsteads run helper --project /path/to/project --dry-run
```

After reviewing the preview, omit `--dry-run` to launch OpenCode. The project's trust, native configuration, MCP/provider settings, authentication, and session state remain native. See [separate-project launch](runtimes.md#separate-project-launch) and [native acceptance](native-acceptance.md).

Use `soulsteads capabilities` or `soulsteads capabilities --runtime pi` to inspect supported mappings and qualification limits without probing installed runtimes. See the [capability matrix](runtimes.md#capability-matrix) for current limits.

## Track and restore

Agent Home's Git commands intentionally track a narrow allowlist of identity, configuration, and skill files. They do not push or publish a repository.

```sh
soulsteads commit helper
soulsteads commit helper -m "Personalize the agent"
soulsteads log helper
soulsteads revert helper COMMIT_ID
```

Without `-m`, `commit` creates a local message from the changed-file count. It needs no network or AI service and does not put file contents or names in that message. An explicit blank message is rejected. No safe changes means no new commit.

### Keep selected workspace outputs

With the current source CLI, include selected workspace outputs in local history
by naming each file relative to the Home:

```sh
soulsteads commit helper -m "Keep the deliverables" \
  --workspace-file 'workspace/reports/project notes.md' \
  --workspace-file workspace/reports/summary.txt
```

Choose individual files up to 64 MiB. Repeat the option to record later edits or
deletions. Unselected files stay outside the commit, including edits to
previously tracked workspace files. This works with existing Homes without
changing their ignore rules. Home records the selected bytes without Git clean
filters. It rejects links, special files, paths inside nested repositories, and
common credential and runtime-state paths.

### Handle changes during a commit

If an editor changes a selected file while Home stages and validates it, Home
refuses the operation and preserves the existing Git staging and the editor’s
current contents. A save after that validation remains in the worktree. Home
can commit the already staged version. Review the file and select it again to
record the later edit. If Git changes the branch or its tip during the
operation, review `git status` and `git log -1` before retrying. Workspace
selection requires Git to support the reference transaction check. Finish a
Git merge, cherry-pick, revert, or rebase before using `--workspace-file`.
The managed-only commit path remains available for compatible operations.
If Git reports an error after recording the commit, inspect its reported
commit ID and `git status` before you try again.

### Restore tracked files

`soulsteads revert` accepts a hexadecimal ancestor commit ID, requires a clean
Home, and creates a new commit restoring managed Home files. Workspace files
stay at their current versions even when tracked. Use Git from the Home root to
inspect a tracked workspace revision:

```sh
git show 'COMMIT_ID:workspace/reports/summary.txt'
```

To restore it in place, save your current output first and run
`git restore --source=COMMIT_ID -- workspace/reports/summary.txt`. This replaces
the worktree file. Review the restored bytes and commit them explicitly if you
want that version in Home’s history.

### Keep private data outside Git

Review contents before tracking them. Git history retains earlier versions
after deletion, and ignore rules do not encrypt credentials or runtime state.

## Install and improve skills

Install a reviewed local skill directory, then commit the result when appropriate:

```sh
soulsteads skill install helper /path/to/my-skill
soulsteads commit helper -m "Install my-skill"
```

The source must be a local, non-symlink directory with `SKILL.md` YAML frontmatter containing a lowercase hyphenated `name` and a one-line `description`. Unsafe paths, links, special files, hidden Git metadata, secret-named files, collisions, and traversal are refused. Installation copies files locally, executes nothing, and does not fetch a network dependency. Inspect third-party instructions before installing them: non-executable text can still direct an agent to take harmful actions.

Learning is off in new Homes. The [learning configuration](runtimes.md#learning-configuration) explains proposals and narrow scoped changes; [skill review](skill-review.md) explains reviewing one exact draft before it touches an active skill. Native runtime permissions, not this workflow, remain the enforcement boundary for agent file access.

## Safety and privacy

Agent Home is not a sandbox or a secret scanner. The native tool can still use its normal machine permissions and global settings. Review imports and third-party skills before running a session. Keep credentials out of tracked files; ignored files are not encrypted.

## Development

Install the `hermes` and `settings` extras to run the full source suite:

```sh
PYTHONPYCACHEPREFIX=/tmp/soulsteads-pycache uv run --no-project --with '.[hermes,settings]' python -m unittest discover -s tests -v
uvx ruff check soulsteads tests
uv build --out-dir /tmp/soulsteads-dist
```

Tests create disposable homes and real local Git repositories. They do not invoke
paid model calls, copy private agents, or mutate user-level runtime configuration.


## Related workflows

- [Runtime configuration](runtimes.md): adapters, Hindsight, native trust, learning, project launch, and Messaging.
- [Hermes import](hermes-import.md) and [OpenClaw import](openclaw-import.md): inspect first; apply imports only after review. To update an existing Home without starting over, see [source sync](source-sync.md).
- [Settings](settings.md), [shared settings](shared-settings.md), and [credential vault](credential-vault.md): optional configuration and credentials stay in their dedicated workflows.
- [Publication contract](publication-contract.md): synchronization is atomic per file, not a cross-file transaction; stop other editors and native readers during updates.
