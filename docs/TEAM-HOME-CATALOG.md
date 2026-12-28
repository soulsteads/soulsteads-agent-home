# Team Home catalogue: design proposal

**Status: design only.** Agent Home remains a standalone local tool. This proposal does not implement a service, named accounts, a database, file sharing, or a new credential authority.

## Goal

A team should be able to discover which intentionally shared agent Homes exist without seeing an operator's private instructions, memories or runtime configuration. The Home stays in the custody of its operator. A teammate's ability to see a catalogue entry must not grant access to the Home's contents, credentials or ability to launch its agent.

## Current boundaries

The source audit is pinned to [main at 00cf8481](https://github.com/soulsteads/soulsteads-agent-home/tree/00cf8481fb78bd5a43c356d6cf320d0a2983b53b). This is a source snapshot, not evidence of a new released capability. The documented quickstart installs v0.4.0. Current source defaults to `~/.soulsteads/home/agents/<name>`; the pinned v0.4.0 CLI requires the explicit `--agents-dir "$HOME/.soulsteads/home/agents"` option for that root. No migration or legacy search is implied.

| Existing local behavior | What a future catalogue must preserve |
| --- | --- |
| [Home creation, validation and local Git lifecycle](https://github.com/soulsteads/soulsteads-agent-home/blob/00cf8481fb78bd5a43c356d6cf320d0a2983b53b/soulsteads/core.py) | A Home's local name and path are not authenticated team identities. Git history stays local; deletion from the current tree does not erase earlier content. |
| [Native projections](https://github.com/soulsteads/soulsteads-agent-home/blob/00cf8481fb78bd5a43c356d6cf320d0a2983b53b/soulsteads/runtimes.py) | Generated runtime files can contain copies of identity, instructions or curated memory. These files are not safe catalogue metadata. |
| [Settings planning, application, export and import](https://github.com/soulsteads/soulsteads-agent-home/blob/00cf8481fb78bd5a43c356d6cf320d0a2983b53b/soulsteads/settings.py) | Existing scoped settings plans and explicit exports do not authorize team sharing. Recognized credential checks are not a general secret scanner. |
| [Optional host credential vault](https://github.com/soulsteads/soulsteads-agent-home/blob/00cf8481fb78bd5a43c356d6cf320d0a2983b53b/soulsteads/vault.py) | The current optional vault requires Linux Secret Service and a persistent unlocked default keyring; Keychain support is not present on main. Entries belong to the selected local user's keyring and absolute Home path. No catalogue credential access, alias enumeration, copy or relocation is implied. |
| [Native runtime and optional Hindsight memory](runtimes.md) | The native tool owns execution, sign-in and permissions. External memory requires its own separately configured authorization; Home metadata grants no access. |

See [Home workflow](home-workflow.md), [settings](settings.md), [credential vault](credential-vault.md) and [source sync](source-sync.md) for the current local contracts.

## Optional team metadata

Keep the current local CLI and folder/Git workflow usable without a service, database, registration, login or network connection. The future team catalogue is a separate opt-in service. For that service, prefer a product-local SQLite database out of the box; qualify PostgreSQL as an optional repository implementation later. Do not relocate local Homes, native runtime state, Git history or credentials into either database.

A future catalogue entry should use a stable opaque Home identity, an explicit team scope, an authenticated operator binding and a metadata revision. A host-side enrollment decision, not a caller-supplied local path or displayed name, establishes that relationship. Two agents can use the same display name in the same or different teams without becoming the same identity.

Allow only deliberately selected metadata such as a catalogue display label and coarse supported runtime information. A metadata preview must show exactly what will be visible before consent. Do not automatically derive catalogue text from private files. In particular do not include:

- Absolute or relative Home paths, filesystem or machine identifiers.
- Manifest contents, managed-file fingerprints, Git commit IDs or history.
- Private identity, instructions, memory, skill contents, notes or workspace files.
- Generated native configuration, provider endpoints, credential aliases, values or references.
- Native session IDs, external memory service or bank identifiers, or operator account/key material.

New catalogue membership and Home access are denied by default. Grant catalogue visibility independently of any future editor, artifact recipient or launch permission. Team membership, a displayed username or access to another Home is not a substitute for a Home-specific grant. Recheck current scope and grant state when serving each list or detail operation. Revocation must stop future authorized reads; re-enrollment must not reactivate an old authorization.

## Deliberate sharing is a separate operation

A metadata entry is not an export. If document or skill sharing is added later, require a separate explicit decision for one reviewed artifact, exact revision, intended audience and requested operation. Show the selected content and audience before confirmation, refuse stale previews, and make subsequent changes require fresh consent. Keep local source files unchanged. No automatic inclusion of another file, directory, Git history, generated runtime state or credential. A shared artifact must never implicitly install a skill, launch an agent, provision a provider, or authorize tool access.

Revocation prevents subsequent authorized distribution, but cannot recall already-downloaded copies. Document that distinction before export. Mutually distrustful users require appropriate OS/process isolation; a shared user account, keyring or database does not create that boundary.

## First acceptance milestone: metadata-only fixture

Use synthetic identities and disposable SQLite data. No real Home files, live credential stores, runtime process, Git operations, imported agent, production router, external memory endpoint or provider account may be accessed. The first fixture is a test-only contract, not shipped multiuser support. The separate [#97 reference](https://github.com/soulsteads/soulsteads-agent-home/pull/97) illustrates isolated metadata visibility and inert share-reference decisions in memory; it does not provide SQLite persistence, authentication, actual export or a catalogue service. The persistence and native admission gates remain future work.

| Case | Pass criterion |
| --- | --- |
| Default standalone | Ordinary local Home creation and inspection remain independent of catalogue configuration. |
| Two teams, same name | Two synthetic Homes share a display label and overlapping local identifiers; only the separately admitted opaque entry in the current scope is returned. |
| Unknown or foreign entry | A reader without an explicit grant gets no metadata; inaccessible and nonexistent resources have equivalent results. |
| Scoped sharing | An explicit metadata-only grant admits one entry; it does not reveal another Home or create edit/export/launch authority. |
| Projection and preview | Returned fields match the explicit allowlist and displayed preview; all private fields above remain absent, including synthetic sentinel values and references. |
| Revision and revocation | A changed or revoked grant prevents the old scope from reading the entry; regrant requires new authority. The other team remains unaffected. |
| No local side effects | The fixture neither traverses Home directories nor reads a vault, creates an export, imports a skill, or starts a runtime. |
| Persistence | Reopening the disposable metadata database preserves current grants and does not restore revoked access. |

Before any product route is exposed, separately qualify real named-account authentication, scope-bound session lifecycle, host enrollment, all list/detail and mutation paths, recovery and audit boundaries, UI and CLI usability, and equivalent transaction semantics for any optional PostgreSQL backend. Artifact sharing needs independent preview, exact-revision binding and recipient/readback tests. Live credentials and runtime execution remain outside this catalogue milestone.
