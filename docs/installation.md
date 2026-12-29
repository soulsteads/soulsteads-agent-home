# Install, use and recover a standalone Home

**[Agent Home](../README.md)**  /  [All guides](guide.md)

You can create and verify a Home without an agent runtime, model account, or any
other Soulsteads product. To run an agent later, install and sign in to the
[agent tool you choose](runtimes.md). The Codex example farther down has its own
requirements.

## Choose an installation method

| Method | Best for |
| --- | --- |
| [One-command install](#one-command-install) | A normal private CLI installation. |
| [Exact artifact](#install-an-exact-artifact) | A reviewed wheel or source archive. |
| [Platform archive](#platform-archives) | An offline installation for your platform. |
| [Debian package](#debian-package) | A package-manager installation. |

## One-command install

Run this in Bash on a machine with Python 3.11+, Git, `curl`, and [`uv`](https://docs.astral.sh/uv/getting-started/installation/):

```bash
curl -fsSL https://raw.githubusercontent.com/soulsteads/soulsteads-agent-home/main/install.sh | bash
```

### What gets installed

The script selects the latest stable GitHub release, verifies its complete published checksum manifest and the wheel’s SHA-256, and installs it in a private per-user environment. The verified v0.4.0 wheel matches Homebrew. The installer trusts the project’s official release and its published checksums. The `soulsteads` launcher is published under `~/.soulsteads/bin` by default, or an absolute `SOULSTEADS_BIN_DIR` or `XDG_BIN_HOME` override, in that order. Rerun the same command to upgrade the default installer-owned launcher; use `--version` to select an exact release. Verified repeat installs leave the launcher unchanged. Existing Homes are not changed. Source installs, custom launcher locations and unrelated files still refuse replacement. Each release has its own private Python environment under `XDG_DATA_HOME` or `~/.local/share`, not configuration.

### Verify the CLI

The installer checks and prints the CLI version before publishing the launcher. If it prints an `export PATH` command, run that command, then run `soulsteads --version`. [Create your own Home](../README.md#get-started) as a separate step. Current source creates named profiles under `~/.soulsteads/home/agents/<name>`; the published v0.4.0 CLI needs the explicit `--agents-dir "$HOME/.soulsteads/home/agents"` option for that root. No old profiles are moved or searched. Installation does not create a Home, log into a model, run an agent or start a service.

<a id="optional-offline-developer-check"></a>

### Install an exact version

To install an exact supported release instead, select its tag:

```bash
curl -fsSL https://raw.githubusercontent.com/soulsteads/soulsteads-agent-home/main/install.sh | bash -s -- --version v0.4.0
```

When you explicitly choose a published prerelease, the installer can use the available universal Python wheel before all platform archives are ready. This partial-release check requires `jq` and HTTPS access to `api.github.com`. If GitHub's API is unavailable or rate-limited, wait and retry; the installer cannot confirm the prerelease until the check succeeds. The selected wheel must appear in the official release with matching published checksums; regular release installs still require the full manifest. Prereleases are for testing and are never selected by the default command. In particular, v0.4.1 has a known Git 2.47 issue when saving selected workspace files; wait for the fixed release for that workflow.

To build directly from the official main branch (requires local Python 3.11+, Git and uv):

```bash
curl -fsSL https://raw.githubusercontent.com/soulsteads/soulsteads-agent-home/main/install.sh | bash -s -- --source
```

The source option resolves and checks out one exact main commit, verifies the existing Platform source contract, then calls its `build.sh`. It creates a private environment without overwriting an existing launcher. It does not fall back to source after a failed release download. Historical v0.3.0 reports installed package metadata because its CLI predates `--version`; v0.1.0 has no supported release wheel.

For developer checks only, `bash install.sh --installed` uses the existing CLI to create a temporary example and writes its offline verification report. “Needs review” means some offline checks could not be completed; see the report for details. Remove the printed example directory when the check is done.

## Install an exact artifact

Obtain the reviewed source archive or wheel and its SHA-256 from your distributor.
If no wheel is provided, build one from the source archive. A source checkout or
a passing local install does not establish a hosted package or CI result.

Use a fresh directory outside any Git repository; do not unpack a private Git
history into it. This path requires Python 3.11+ with `venv` and `pip`; install
your distribution’s venv/pip packages if it ships them separately:

```sh
mkdir -p "$HOME/home-preview/source"
cd "$HOME/home-preview"
# Set SOURCE_ARCHIVE to the supplied, hash-checked source tar file.
tar -xf "$SOURCE_ARCHIVE" -C source
# The build directory must contain pyproject.toml. If the archive has a wrapper
# directory, use ./source/<directory> in place of ./source on the next line.
python3 -m venv .venv
.venv/bin/python -m pip wheel --no-deps --wheel-dir dist ./source
.venv/bin/python -m pip install './dist/soulsteads-0.4.0-py3-none-any.whl[settings]'
export PATH="$PWD/.venv/bin:$PATH"
soulsteads --help
```

Use the wheel filename printed by the build if you are installing a different version.
Building requires access to public build dependencies (`setuptools>=77`); installing
`[settings]` also downloads `tomlkit>=0.12,<1` unless already supplied locally.
For a supplied wheel, omit extraction/build and install the exact wheel path with
`[settings]` instead. A wheel installation does not require Git history or the
source directory. Git is still needed to create and version Homes.

### Platform archives

Agent Home publishes Python wheel bundles for Linux x86-64 and ARM64, and macOS
Intel and Apple Silicon. Each archive contains the pure-Python wheel, the
license and notice, and an offline installer. Choose the archive for your
machine, verify its digest in the release's `SHA256SUMS`, and unpack it into a
temporary directory. With Python 3.11+ and its `venv` module available, run the
extracted `install.sh` with an absolute path to a new private installation
directory:

```sh
bash ./install.sh "$HOME/.local/share/soulsteads-archive"
"$HOME/.local/share/soulsteads-archive/bin/soulsteads" --version
```

The archive installer refuses existing paths. Use the updated wheel to upgrade
an existing Python environment. Optional extras such as Hermes import can be
installed separately. Git is required to create and version Homes.

## Debian package

The release has a single architecture-independent Debian package. Verify it
against the release manifest before installing with `apt install ./soulsteads-agent-home_0.4.0_all.deb`.

For Debian 13 or later, build a binary package from a clean checkout with
`uv` and `dpkg-deb` available. This does not install the package or activate a
service:

```sh
scripts/build-deb.sh --out-dir ./dist/debian
```

The command builds the wheel from source, installs its payload under
`/usr/lib/python3/dist-packages` in `soulsteads-agent-home`, generates the
`/usr/bin/soulsteads` entry point, and smoke-tests an extracted package from an
isolated `HOME` and `PYTHONPATH`. The package depends on Python 3.11+ and Git;
its Hermes, settings, and Linux vault extras are Debian `Recommends`. Agent
Home has no system service or global configuration file; system packaging
does not create active configuration in `/etc/soulsteads/home/` or create
profiles for anybody. The package-managed command remains in `/usr/bin`,
and each invoking user's private profile/config root is the same as for the
source CLI. Never put mutable Home repositories or runtime state under `/etc`.

The Debian version is derived from the built wheel's release version. It
preserves prerelease and epoch ordering; Python local version labels (such as
`+local`) are not supported for Debian builds. Epochs appear as `%3a` in artifact
filenames and `:` in package metadata.

## First useful work

This example uses the separately installed and signed-in Codex CLI on PATH.
Install the `settings` extra for Codex TOML edits (`tomlkit`); normal Home
commands do not need it. Home does not install Codex or supply credentials.

### Create a Home and set your model

Create a new canonical Home. Set the model to one your existing Codex account
supports; the name below is a placeholder, not a required model:

```sh
soulsteads create packer --runtime codex --path "$PWD/packer" --no-skills
soulsteads config ./packer --shared-json '{"model":"YOUR_SUPPORTED_CODEX_MODEL"}'
```

### Add identity and a task

Edit `packer/SOUL.md` and `packer/USER.md` with your agent identity and project.
Install a reviewed local skill directory containing `SKILL.md` and its referenced
files with `soulsteads skill install ./packer /path/to/skill`. Installation copies
files locally and executes nothing. Place task input in `packer/workspace/`.

```sh
soulsteads config ./packer --sync
soulsteads verify ./packer
soulsteads commit ./packer -m 'Reviewed working baseline'
soulsteads log ./packer
soulsteads run ./packer --dry-run
soulsteads run ./packer
```

### Check a real result

Complete Codex's explicit trust step for the Home itself, not just its workspace.
Without trust, native project configuration may be ignored even when skills are
listed. Ask Codex to read the installed skill and its reference, compute an output
from the input, write it under `workspace/`, and read it back. Inspect the artifact
yourself. A successful offline `verify` alone does not prove native task success.

### Work in a separate project

For an explicitly selected project, use `run ./packer --project /absolute/project
--allow-context-in-argv`. This consent exposes Home identity/skill text in process
arguments; dry-run redacts it. Native project settings retain their own scope.
The rehearsal selected the Home's own `workspace/` and used `exec --ephemeral`
for one fresh task. Home-root interactive launch remains the simpler entry point.

## Recover one bad tracked Codex configuration

Stop native sessions before editing/restoring. Record the baseline commit ID
from `soulsteads log`. If a later edit leaves `.codex/config.toml` malformed,
`verify` reports a structural failure and `config --sync` names the native
configuration conflict; neither reports a parser line number. Sync does not
silently replace the damaged file. Review the diff. If retaining the failed configuration
in local history is appropriate and it contains no secrets:

```sh
soulsteads verify ./packer
soulsteads config ./packer --sync
soulsteads commit ./packer -m 'Record failed local configuration before recovery'
soulsteads revert ./packer BASELINE_COMMIT_ID
soulsteads verify ./packer
soulsteads log ./packer
soulsteads run ./packer
```

### What a successful recovery restores

The first two commands are expected to report the malformed configuration.
Replace `BASELINE_COMMIT_ID` with the reviewed hexadecimal ancestor ID.
Restore requires a clean Git status and creates a new commit. Ignored runtime
state and workspace output stay in place. Set aside any unignored, untracked
files privately before restoring, then return them after verifying the result.
Operator-owned native
settings present in the baseline return with that snapshot. Changes made after
the baseline are not merged into the restored configuration. Start a fresh native
process to load it. Restoring a revision that is already checked out, with no
diff against HEAD, is refused with "revision is already checked out" and changes
nothing. Git restore does not restore ignored native sessions or
credential state, and is not a memory-service rollback.

## Qualified scope

The documented recovery path covers tracked Home files. Check compatibility
with the exact versions of Python and the native runtime you install. The source
workflow declares Ubuntu/macOS and Python 3.11/3.13; other combinations may differ.

Home retains its Apache-2.0 license and NOTICE. Native Codex and optional
third-party dependencies have their own licenses and terms. The built wheel
includes Home's LICENSE and NOTICE; this rehearsal is not an audit of every
native dependency or hosted service.

Hindsight is optional. This install and recovery path does not require a memory
service and does not test one. See [native compatibility and release limits](native-acceptance.md)
for the separately scoped memory behavior.

## Release package verification

The release workflow builds the package matrix on pull requests and on the
exact main commit. It produces an Actions artifact named
`verified-agent-home-release-<commit>` with the wheel, source distribution,
four platform archives, one Debian package, and `SHA256SUMS`. Both Linux jobs
install the same collected Debian asset. Each package build also verifies that
an existing Home created with the published v0.3.0 wheel retains its files and
Git history after upgrading to the new wheel.

For a release, use the artifact for the reviewed main commit after all native
and Debian jobs pass. Confirm that the release tag resolves to that commit,
verify the exact asset names and checksums, and attach those bytes to the draft.
Verify the draft's uploaded digests before publishing. Once published, verify
the checksums at the public download URLs before updating the shared installer
or Homebrew tap.
