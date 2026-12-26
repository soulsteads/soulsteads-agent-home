# Agent Home architecture

**[Agent Home](../README.md)**  /  [All guides](guide.md)

Soulsteads Agent Home is a local CLI for creating and maintaining a portable,
Git-backed agent definition. It prepares native configuration for OpenCode, Pi,
Codex, and Claude Code, but it is not an agent runtime, a service, or a sandbox.
The selected harness owns the agent loop, sessions, authentication, tools,
permissions, approvals, and any global configuration it normally loads. This guide
describes the behavior implemented on this repository's public `main` branch.

```mermaid
flowchart TD
  U[User] --> C[soulsteads CLI]
  C --> H[Agent Home: standalone local Git repository]
  H --> D[Canonical instructions, skills, and manifest]
  C --> G[Generated native configuration]
  D --> G
  G --> R[Selected runtime adapter]
  R --> X[Native harness]
  X --> S[Native sessions, tools, permissions, and auth]
  V[Optional vault, providers, and imports] -.-> C
```

## One portable definition, several native views

Think of the Home as three layers: the editable definition, native projections of that definition, and the separately installed agent runtime. The first two are managed locally; the third owns actual execution.

The Home is a standalone local Git repository. Its canonical, user-maintained
identity and instructions are `USER.md`, `SOUL.md`, `AGENTS.md`, and curated
`MEMORY.md`; `skills/` is the one portable skill tree. `soulsteads.json` records
the schema, Home name, selected launch default, generated-file hashes, and
configured optional features such as learning or Hindsight wiring. Git history is
there to track this bounded Home content and to restore a previous tracked state
by making a new commit—not by resetting history.

Native files are projections or references, not a second source of agent truth.
OpenCode and Claude Code include canonical Markdown; Pi and Codex receive generated
additive instruction snapshots because their integration mechanisms differ. Managed
skill links expose the same `skills/` tree to each harness. After a canonical edit,
`config --sync` refreshes the projections; it does not reload an active session.
Generated-file ownership hashes let the CLI detect conflicting edits to content it
owns, while unrelated supported native settings are preserved. Review the resulting
Git diff before committing. See [runtime adapters](runtimes.md#direct-launch-and-refresh)
for adapter-specific behavior and limits.

`workspace/`, ignored runtime directories, session state, caches, native login
state, provider configuration, and runtime permissions are intentionally not
canonical Home content. A Home does not move those things between harnesses or
make their behavior portable. It also does not create a trust boundary: the
runtime may still load global configuration and retains its ordinary machine access.

## Sync and launch boundary

A normal Home-root launch follows this implemented path:

```mermaid
sequenceDiagram
  actor User
  participant Home as Git-backed Home
  participant CLI as soulsteads
  participant Native as Native config
  participant Runtime as Chosen harness

  User->>Home: edit canonical Markdown or skills
  User->>CLI: config --sync
  CLI->>Home: validate manifest and managed ownership
  CLI->>Native: render or update owned projections
  CLI-->>User: report changed files for review
  User->>CLI: run HOME
  CLI->>Home: validate selected Home
  CLI->>Runtime: launch from Home root with native inputs
  Runtime->>Native: read configuration and instructions
  Runtime-->>User: own session, tools, approvals, and auth
```

Sync preflights native files and refuses conflicting owned edits; its publication is
atomic per file, not a transaction across every file. A failed multi-file refresh
therefore requires inspection before retrying. Launch is optional: a user can start
a supported harness directly from the Home root once native files exist. For a
separate project, `run --project` explicitly selects Home identity and skill guidance
where qualified; the project, native trust, MCP/provider settings, authentication,
and session state remain runtime-owned. Some adapters require explicit consent before
private context is put in process arguments. The [native acceptance guide](native-acceptance.md)
records which paths have been qualified and which do not.

## Deliberate authority points

Settings changes use a plan/apply split. `settings set` builds a reviewable JSON
plan from observed Home-native files without launching a harness or opening a
credential store. `settings apply` re-creates that plan against current files and
refuses stale or modified input. It writes only Home-local native configuration,
preserves Soulsteads-owned identity and Hindsight fields for their dedicated
workflows, rejects literal credentials, and does not claim that static configuration
is runtime-effective. Details, formats, and precedence limits are in the
[settings guide](settings.md).

The normal `commit` command also has a narrow authority boundary: it stages only
an allowlisted set of identity, configuration, and skill paths. It does not publish
a remote or manage an arbitrary project repository. Skill installation is local-only
and validates a safe, local skill tree before copying it; it does not execute the
skill.

## Optional connections stay explicit

Importers can inspect an explicitly selected Hermes profile or OpenClaw workspace
before `--apply`; they create a fresh Home and do not transfer live sessions,
schedules, messaging ownership, gateways, or authentication. See the
[Hermes import guide](hermes-import.md) and [OpenClaw import guide](openclaw-import.md).

Optional Hindsight configuration stores an HTTPS endpoint and an environment-variable
name in native project configuration; the harness owns connection, approval, and
tool invocation. Provider definitions and credentials remain native. The optional
Linux credential vault stores values in the user's Secret Service keyring and injects
selected variables only for an explicit managed launch; it never writes a secret to
the Home or Git. See [credential vault](credential-vault.md). These optional paths
extend a Home's configuration without changing the core rule: canonical portable
intent is Git-backed, while execution and live state belong to the selected runtime.

## Where to look in the code

- [`core.py`](../soulsteads/core.py) defines the Home layout and writes managed files.
- [`launch.py`](../soulsteads/launch.py) builds the native launch for the selected harness.
- [`settings.py`](../soulsteads/settings.py) builds and validates settings plans.
