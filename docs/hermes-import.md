# Import a Hermes agent

**[Agent Home](../README.md)**  /  [All guides](guide.md)

Import an explicitly selected local Hermes profile into a **new, private**
Soulsteads agent home. Inspection is read-only by default. Applying an import
creates files and local Git history; it does not run the agent, install a service,
authenticate a provider, or move a messaging connection.

Newly imported Homes start with learning off. After reviewing the imported skills,
select `soulsteads config <home> --learning propose` or an explicitly named
`scoped-apply` policy. The generated policy takes precedence over generic imported
learning guidance; it does not translate Hermes-only tools or grant permissions.
See [learning configuration](runtimes.md#learning-configuration).

Inspection uses POSIX file-safety checks. Applying imports uses `renameat2` on
Linux and `renameatx_np` on macOS to publish the new home atomically. The
destination filesystem must support exclusive rename.

Use the source owner's account and an authorized source directory. Do not import
somebody else's profile merely because you can read it. All examples below are
generic placeholders. Never copy a real profile into this public source checkout.

## Install the optional importer

Ordinary Soulsteads commands need only Python's standard library. Hermes uses
YAML, so direct import also needs the maintained PyYAML parser:

```sh
uv tool install 'soulsteads[hermes] @ git+https://github.com/soulsteads/soulsteads-agent-home.git'
# From this source checkout instead:
uv tool install '.[hermes]'
```

Use an isolated tool environment, not a system-wide Python installation. The
importer reports an actionable error if its optional dependency is missing;
other commands do not require it. Do not substitute a hand-written YAML parser.

## Inspect first

Choose the destination name, a supported target runtime, and the source Hermes
home. `--source` is the **parent Hermes home**, not its `profiles/<name>` directory:

```sh
soulsteads import-hermes helper \
  --source "$HOME/.hermes" --profile helper \
  --runtime opencode --path "$HOME/agents/helper"
```

`--profile default` selects the source directory itself. A named profile selects
`SOURCE/profiles/PROFILE`. The command does not use Hermes's active-profile
selection or inherit a different profile silently. Source identifiers are matched
exactly, including supported underscores; the new Home name remains a lowercase
hyphenated slug. To import a separately located
Hermes home, pass that directory as `--source` and select `--profile default`.

Review the JSON report locally. It describes selected files/skills, omissions,
blockers, and required manual work without printing file contents, secret values,
or memory bodies. Absolute source/destination paths remain in the ignored private
receipt, not in the public JSON report. Agent and skill names can still be sensitive
metadata; redact reports before sharing them.

The importer reads only the explicitly selected source and any explicitly supplied
workspace. It does not execute Hermes, plugins, skill scripts, or instructions
found in those files. It does not copy a workspace, Vault, session database,
conversation history, or scheduler state recursively.

### Preview a profile for Codex linkage

Use `--preview-link` with an explicit `--profile` and `--workspace` to inspect a
profile for use in Codex. Pass `--profile default` to select the default profile.
The workspace and the Hermes source must be separate directories. The
preview names the selected documents and skills, shows whether Hermes disabled
the user profile or curated memory, and identifies the Codex account and model
choices required before launch. Curated memory is excluded from this preview.

```sh
soulsteads import-hermes helper --preview-link --runtime codex \
  --source "$HOME/.hermes" --profile helper --workspace "$HOME/projects/example"
```

The command returns the JSON preview with exit status 1 if source tools, MCP,
permissions, external memory, skill discovery, or custom terminal settings
require support that the preview cannot verify. A nonlocal terminal backend
or an explicit terminal working directory requires manual review. An explicit
Hermes CLI toolset, including an empty selection, also requires manual review;
Codex tool permissions are not inferred from it. The preview
runs offline and creates no Home or binding. Its compatibility report contains the
versioned findings. Migration transfer and runtime readiness appear in ordinary
inspection and import reports. Link preview detects a Hindsight configuration
entry without reading its contents. Use the same command again to
inspect current source files after an edit.

### Compatibility findings

Inspection and import reports include an additive `compatibility` object with
`schema_version: 1` and fixed-ID `findings`. Each finding has `id`, `category`,
`status`, `consequence`, and `next_action`. Status distinguishes selected source
files, template defaults, disabled configuration, required manual work, and state
that is deliberately not transferred. These describe the import plan, not proof
that the destination runtime can use the imported files.

MCP, model/provider, tools, permissions, external memory, other runtime settings,
and unknown configuration are classified separately. Findings never echo arbitrary
configuration keys or values, endpoints, credentials, or document contents.
Existing top-level report fields remain available; meaningful untranslated settings
still require explicit `--allow-partial` acknowledgement. Names in the existing
profile/skill lists remain potentially sensitive: reports are not public fixtures.

`not_transferred` findings cover sessions, schedules, messaging ownership, and
OAuth credentials whether or not those states exist. They describe boundaries;
they do not mean the importer inspected those stores. No new connection,
permission, scheduled job, or external memory behavior is enabled.

### Actionable readiness

The additive `compatibility.readiness` object keeps the existing compatibility
`schema_version` and `findings` shape intact. Its fixed-ID `transfers` distinguish
`planned`, `copied`, `missing_manual_setup`, `manual_setup`, `not_selected`,
`not_configured`, and `not_transferred`. A preview reports selected portable files
as `planned`; an applied import changes those entries to `copied` only after it
writes them. `copied` means file transfer only, not that the target runtime loaded
the file.

`runtime_status_values` lists `not_run`, `passed`, and `failed`. Import and preview
always leave each exact `runtime_checks` entry at `not_run`. The importer has no
runtime-check recorder. Static configuration, permissions, local connectivity,
or mocked tests cannot turn a runtime check into `passed`; record a result only
after witnessing the named check in the target runtime, with details kept in a
private review record rather than the public report.

Configured fallback models are manual setup, not proof of provisioning or correct
provider/model identity. Chat ownership and routing, required tool/MCP availability,
permissions, and external-memory scope also remain manual. The public readiness
report uses fixed identifiers and action text; it does not include arbitrary
configuration keys, values, endpoints, tokens, internal paths, or document contents.

### Workspace instructions

If identity instructions live in a workspace rather than the profile, explicitly
supply that workspace:

```sh
soulsteads import-hermes helper \
  --source "$HOME/.hermes" --profile helper --runtime claude \
  --workspace /path/to/authorized-workspace --path "$HOME/agents/helper"
```

Profile-root files take precedence over workspace fallbacks; `memories/USER.md`
and `memories/MEMORY.md` take precedence for those two documents. Missing documents
retain generic Home templates. Imported `AGENTS.md` is prefixed with the Home
identity-file reading instruction; its exact original bytes are also preserved
privately in `.runtime/hermes/AGENTS.md`. Other imported core documents keep their
original bytes.

`memory.user_profile_enabled: false` excludes `USER.md`, and
`memory.memory_enabled: false` excludes `MEMORY.md`, independently. Inspection
and apply skip reading the corresponding source document at every supported
location, including workspace fallback. The new Home keeps its generic template
for each skipped document; this does not set the destination runtime's memory
policy. Absent flags default to enabled. Boolean values, `0`/`1`, and the text
forms `true`/`false`, `yes`/`no`, and `on`/`off` are accepted. An unrecognized
value stops the import before context is read, without echoing the value.

The importer does not follow `terminal.cwd` automatically. A configured path is
not permission to inspect an unrelated workspace. Only supported root identity
files are considered from an explicit workspace, not its projects or Vaults.

### Skill selection

Selection uses the local profile skill catalogue and the requested source
platform's filters. Use `--platform matrix` or `--platform mattermost` when
importing that surface instead of the default `cli` selection.

- Global `skills.disabled` and the selected `skills.platform_disabled` are combined.
- Hermes's essential `hermes-agent` exception remains eligible.
- Selected skills are converted to standard [Agent Skills](https://agentskills.io/specification)
  frontmatter. Names must be lowercase hyphenated identifiers of at most 64
  characters; descriptions must be nonempty and at most 1024 characters. Hermes
  discovery fields are consumed for selection, then removed from the output.
  Supported license, compatibility, and string-valued metadata are retained;
  Hermes-specific metadata is removed.
- Disabled nested skills must not reappear as assets of an enabled parent.
- Unsupported discovery tiers, including external or conditional sources, are
  reported rather than silently treated as a complete effective catalogue.
- Markdown bodies and supporting assets keep their original bytes; only SKILL.md
  frontmatter changes. The shared `.agents/skills` and `.claude/skills` aliases
  expose the converted catalogue to the external harnesses. The Soulsteads native
  harness discovers the canonical `skills/` directory directly.
- Imported Home instructions explain native skill loading and native-tool
  equivalents for Hermes skill/file/terminal tool references. This is guidance,
  not a rewrite of arbitrary script or tool APIs.
- Skill scripts are copied as files only; no script or installation hook runs.

This is file-format compatibility, not proof that a skill works in the selected
runtime. Instructions can refer to Hermes-only tools and policies. Review them
before running the imported agent. Runtime-global skills can still be discovered;
a local catalogue is not a cross-runtime authorization sandbox.

## Hindsight integration: explicit tools versus automatic behavior

The importer detects `memory.provider: hindsight` and profile-local
`hindsight/config.json`. It preserves that JSON unchanged under ignored private
`.runtime/hermes/hindsight/config.json`, where keys and endpoint/bank details do
not enter Git or public reports. Malformed JSON and duplicate keys are refused;
source changes and optional-file appearance remain part of snapshot verification.
The importer does not inspect shared `~/.hindsight` state or the ambient process
environment.

**Automatic Hindsight migration is not implemented.** The
report identifies it as required manual work rather than claiming memory is ready.
`--allow-partial` acknowledges this omission; it does not install or enable hooks.

The maintained [Hindsight coding-agents integration](https://github.com/vectorize-io/hindsight/tree/main/hindsight-integrations/coding-agents)
supports the target harnesses, but adds a JavaScript dependency and hooks that can
retain conversations and inject memory. Its general installer also changes
user-global harness settings. A scoped importer integration must preserve the
source profile's supported memory behavior without running that global installer
or enabling additional ingestion. After reviewing the imported Home, explicitly
configure bank tools with `soulsteads config <home> --hindsight-url
https://memory.example/mcp/helper/ --hindsight-token-env HINDSIGHT_API_TOKEN`.
This writes each harness's native MCP configuration without reading credentials;
it is narrower than automatic memory and does not preserve retention or injection
behavior. See [native configuration](runtimes.md). No Hindsight server or memory
bank is contacted or modified during import or configuration.

## Apply only after review

Repeat the inspected command with `--apply` to create the destination. Existing
destinations are refused; imports never merge into another Home or overwrite it.
Use a new path for another attempt and preserve earlier candidates for review.

```sh
soulsteads import-hermes helper \
  --source "$HOME/.hermes" --profile helper \
  --runtime opencode --path "$HOME/agents/helper" --apply
```

Hermes-specific settings do not necessarily have equivalent meanings in OpenCode,
pi, Claude Code, Codex, or the Soulsteads native harness. When the report requires manual configuration, review
it and add `--allow-partial` only if you accept the listed omissions:

```sh
soulsteads import-hermes helper \
  --source "$HOME/.hermes" --profile helper \
  --runtime opencode --path "$HOME/agents/helper" --allow-partial --apply
```

Acknowledging an incomplete import does not bypass malformed YAML, unsafe file
checks, duplicate skill IDs, or destination protections. The importer does not
translate unknown permissions into permissive runtime defaults. Generated runtime
configuration follows the existing [adapter contract](runtimes.md), without
changing global model, authentication, MCP, trust, or tool-permission settings.

The optional native harness is also an import target: pass `--runtime soulsteads`
to both inspection and application. After reviewing the omissions, use
`soulsteads config /absolute/path/to/new-home --shared-json` to select canonical
model and permission settings. Configure the endpoint and runtime limits as
operator-owned native settings according to the [adapter contract](runtimes.md#soulsteads-native-harness---runtime-soulsteads-optional).
These are explicit operator choices, not translated legacy settings. Then inspect
`soulsteads run /absolute/path/to/new-home --dry-run` before actual use.
See [native compatibility and release limits](native-acceptance.md) before
treating a successful import as proof of native runtime behavior.

### Credentials and private reference material

The source `config.yaml` is preserved for manual review under the new Home's
ignored `.runtime/hermes/` directory. It can contain credentials and must remain
private. The import report/receipt belongs there too, not in tracked agent files.

### `config.yaml` aliases

For the selected profile's `config.yaml` only, the importer accepts PyYAML safe
scalar, sequence, and mapping anchors/aliases when they expand within the import
limits. Each mapping may have one YAML merge key (`<<`), whose value is one
mapping or a standard YAML sequence of mappings. Explicit local mapping keys
override merged keys, regardless of source order. Duplicate keys are refused,
and merge sources that provide the same key are refused as ambiguous—even when
their values happen to match.

Aliases remain refused in skill frontmatter and every other importer YAML load.
Custom/unsafe tags, undefined or recursive aliases, non-mapping merge sources,
and expansions over the 2 MiB input, 20,000 parser-event, 40 logical-depth, or
100,000 logical-node limits are refused before Python values are constructed.
These are syntax bounds, not a claim that any particular Hermes setting has a
portable target-runtime meaning; unsupported settings still require review.

By default, the importer does not copy `.env`. If explicitly authorized, add
`--include-secrets` to copy only the selected profile's `.env` into private,
ignored `.runtime/hermes/.env`. That reference copy is **not automatically loaded**
by the launcher. Configure supported native credentials separately; never paste
real values into chat or commit them to Git.

OAuth `auth.json`, refresh tokens, runtime credential pools, and ambient gateway
environment variables are not transferred. Do not copy a live refresh token into
a second application that may refresh it concurrently.

The imported Home has private directories/files, local Git history, and no added
remote. Identity, memory, and skills are normal Home files and may be locally
tracked. This tool is **not a secret scanner**: secrets embedded in Markdown or
skill content can therefore enter local history. Inspect the source and report
before applying, and never publish an imported Home without a separate privacy
review. Ignoring a file does not encrypt it.

## Offline verification

```sh
soulsteads verify /path/to/new-home
```

This read-only command requires POSIX file-safety primitives and an existing
standalone Home. It checks the manifest, required identity documents, basic
JSON/TOML adapter syntax, skill metadata and discovery aliases, the original
import receipt's outstanding manual work, and whether private paths are ignored
and absent from the Git index. Source files are size-bounded and rechecked before
returning success; unsafe links, hardlinks, special files, and changed bindings
are refused. It does not repair files or relax permissions.

JSON output contains fixed findings without Home/profile/skill names, paths,
source text, or configuration values. `scope` is `offline-structural` and
`activation_ready` is always `false`. `status` is:

- `passed`: the implemented structural checks passed.
- `needs-review`: metadata parsing or portability/manual migration work remains.
- `failed`: unsafe, missing, or malformed required structure was found.

Exit status is `1` for failed checks and `0` for either other status; automation
must inspect the JSON status to distinguish `passed` from `needs-review`.
Skill YAML validation uses the optional `hermes` extra. Without it, ordinary Home
checks still run and skills are marked `needs-review`, not validated with a
partial YAML parser. Skill portability warnings look for a limited set of
Hermes-specific tool names; they are not an exhaustive dependency analysis.

The command runs only local Git inspection commands (with hooks and filesystem
monitor commands disabled). It never launches a runtime, executes a skill,
contacts MCP/memory/model services, or tests credentials. Valid adapter syntax is
not native configuration validation or proof of actual instruction loading.
Private-path checks are not a secret-content scan or Git history audit. A receipt
records the original import's omissions; it is not a live integration-health check.

A live profile can legitimately contain shared hardlinked skills or files larger
than the importer's limits. Such a profile currently fails import safety checks,
even with `--allow-partial`; neither import nor verification silently filters it
or declares a successful full migration. Keep the source untouched and resolve
that compatibility boundary explicitly before claiming end-to-end migration.

## Verify before running or connecting Messaging

1. Inspect the imported Home and private receipt; account for every omission.
2. Check which identity, instructions, memory, and skills the target runtime
   actually loads. Importing files does not establish semantic compatibility.
3. Configure and verify model/provider access, MCP, memory services, permissions,
   and approvals through supported target-runtime mechanisms.
4. Use `soulsteads config /path/to/new-home` and
   `soulsteads run /path/to/new-home --dry-run` to inspect the selected runtime
   without launching it. These are local structural checks, not generation tests.
5. Launch only when authorized. A separate Messaging setup must reconcile allowed
   users/rooms/channels and preserve one live owner for each platform identity.

The importer never stops Hermes or starts a competing connector. Cron jobs,
remote-memory banks, bridge state, and conversation history retain their existing
owners. Importing an agent definition does not make its old conversations native
sessions in another harness. Retain the original profile and existing consumers
as rollback until a separately authorized handoff is verified.

## Safety and verification limits

Unsafe YAML, links, special files, ambiguous selections, excessive input, and
existing destinations are refused. Errors are sanitized rather than echoing
source configuration. Do not disable these checks to import an unreviewed tree.

Automated tests use disposable synthetic profiles. They exercise inspection,
application, source preservation, selection, private storage, local Git, and
failure boundaries. They do not establish live Hermes-to-Messaging migration,
provider authentication, or runtime behavior with private agents.

Hermes references:
[profiles](https://hermes-agent.nousresearch.com/docs/user-guide/profiles),
[skills](https://hermes-agent.nousresearch.com/docs/user-guide/features/skills),
and [configuration](https://hermes-agent.nousresearch.com/docs/user-guide/configuration).
