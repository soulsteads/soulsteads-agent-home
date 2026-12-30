#!/usr/bin/env bash
set -euo pipefail
umask 077

die() { printf '%s\n' "$*" >&2; exit 1; }
need() { command -v "$1" >/dev/null || die "Required command not found: $1"; }
require() { need "$1"; }
select_release_hash() {
  if command -v sha256sum >/dev/null; then
    hash_command=(sha256sum)
  elif command -v shasum >/dev/null; then
    hash_command=(shasum -a 256)
  else
    die 'Install sha256sum or shasum first.'
  fi
}

# BEGIN Platform release-resolver.sh (147755eab640fb8271acab05cb8f6dd97f81062c)
# SPDX-License-Identifier: Apache-2.0
# The published release is the authority for dynamic installs. No user-supplied
# host, metadata endpoint, shell interpolation, arbitrary asset, or fallback.
resolve_tag() {
  local endpoint response effective code
  explicit_release_tag=${version:-}
  if [[ -n $version ]]; then
    endpoint="$base/releases/tag/$version"
  else
    endpoint="$base/releases/latest"
  fi
  response=$(curl -q --fail --silent --show-error --head --location --max-redirs 5 \
    --proto '=https' --proto-redir '=https' --connect-timeout 15 --max-time 30 \
    --output /dev/null --write-out '%{http_code}\t%{url_effective}' "$endpoint") \
    || die 'Could not resolve the official published GitHub release.'
  IFS=$'\t' read -r code effective <<< "$response"
  [[ $code == 200 && $effective == "$base/releases/tag/"* ]] || die 'Unexpected published release location.'
  tag=${effective#"$base/releases/tag/"}
  [[ $tag =~ ^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ && ${#tag} -le 40 \
    && $response == "$code"$'\t'"$base/releases/tag/$tag" ]] || die 'Expected a concrete numeric release tag.'
  [[ -z $version || $version == "$tag" ]] || die 'Published tag differs from the requested version.'
}

fetch() {
  local output=$1 limit=$2 duration=$3 url=$4 response code effective host
  response=$(curl -q --fail --silent --show-error --location --max-redirs 5 \
    --proto '=https' --proto-redir '=https' --connect-timeout 15 --max-time "$duration" \
    --max-filesize "$limit" --output "$output" --write-out '%{http_code}\t%{url_effective}' "$url") \
    || die 'GitHub download failed; no artifact was installed.'
  IFS=$'\t' read -r code effective <<< "$response"
  [[ $code == 200 && $effective == https://* ]] || die 'GitHub did not return a successful download.'
  host=${effective#https://}
  host=${host%%/*}
  case "$host" in
    github.com|release-assets.githubusercontent.com|objects.githubusercontent.com) ;;
    *) die 'Unexpected GitHub release attachment location.';;
  esac
  [[ $(wc -c < "$output" | tr -d ' ') -le $limit ]] || die 'Release download exceeds the approved size.'
}

# Only an explicitly selected, officially published prerelease can have an
# incomplete matrix. The public API is authoritative for channel and the
# selected asset's uploaded digest; an older stable tag is not a prerelease.
verify_partial_prerelease() {
  local metadata="$1.release.json" endpoint response
  [[ -n ${explicit_release_tag:-} && $explicit_release_tag == "$tag" ]] || die 'SHA256SUMS is missing the required release payloads.'
  command -v jq >/dev/null || die 'An incomplete prerelease requires jq to verify official GitHub metadata. Install jq or wait for the complete release.'
  [[ $base =~ ^https://github\.com/soulsteads/[a-z0-9-]+$ ]] || die 'Unexpected official release repository.'
  endpoint="https://api.github.com/repos/${base#https://github.com/}/releases/tags/$tag"
  # Do not redirect, authenticate, or parse metadata using text patterns.
  response=$(curl -q --fail --silent --show-error --proto '=https' \
    --connect-timeout 15 --max-time 30 --max-filesize 1048576 \
    --header 'Accept: application/vnd.github+json' --output "$metadata" \
    --write-out '%{http_code}\t%{url_effective}' "$endpoint") \
    || die 'Could not verify official prerelease metadata.'
  [[ $response == 200$'\t'"$endpoint" && $(wc -c < "$metadata" | tr -d ' ') -le 1048576 ]] \
    || die 'Unexpected official prerelease metadata response.'
  jq -e -s --arg tag "$tag" --arg asset "$asset" --arg digest "sha256:$digest" '
    length == 1 and (.[0] |
      type == "object" and .tag_name == $tag and .draft == false and .prerelease == true
      and (.assets | type == "array" and
        ([.[] | select(.name == $asset)] | length == 1 and
          .[0].state == "uploaded" and .[0].digest == $digest)))
  ' "$metadata" >/dev/null 2>&1 || die 'Incomplete release is not a verified published prerelease with the selected asset.'
}

verify_checksum_manifest() {
  local manifest=$1 row name sum count=0 seen=$'\n'
  local pattern='^([a-f0-9]{64})  ([A-Za-z0-9_+.-]+)$'
  digest=
  # Product adapter supplies exact full payload names (never globs or guesses).
  # Reject malformed lines, duplicates, unknown names, incomplete final
  # lines and a missing selected digest. Only verified explicit prereleases
  # may omit other payloads.
  while true; do
    row=
    if ! IFS= read -r row; then
      [[ -z $row ]] || die 'Incomplete SHA256SUMS line.'
      break
    fi
    [[ $row =~ $pattern ]] || die 'Malformed SHA256SUMS line.'
    sum=${BASH_REMATCH[1]} name=${BASH_REMATCH[2]}
    [[ $expected_names == *$'\n'"$name"$'\n'* ]] || die 'Unexpected SHA256SUMS payload.'
    [[ $seen != *$'\n'"$name"$'\n'* ]] || die 'Duplicate SHA256SUMS payload.'
    seen="$seen$name"$'\n'
    count=$((count+1))
    if [[ $name == "$asset" ]]; then digest=$sum; fi
  done < "$manifest"
  [[ -n $digest && $count -le $expected_count ]] || die 'SHA256SUMS is missing the required release payloads.'
  if [[ -n ${required_manifest_name:-} ]]; then
    [[ $seen == *$'\n'"$required_manifest_name"$'\n'* ]] || die 'SHA256SUMS is missing a required product metadata payload.'
  fi
  if [[ $count != "$expected_count" ]]; then
    verify_partial_prerelease "$manifest"
  fi
}
# END Platform release-resolver.sh

# BEGIN Platform source-checkout.sh (147755eab640fb8271acab05cb8f6dd97f81062c)
# SPDX-License-Identifier: Apache-2.0
# Source acquisition only. A generated product installer supplies fixed base,
# source_verify, private work, die and require. The caller owns its lock,
# build output, publication and any separately authorized setup.
git_safe() { git -c credential.helper= -c submodule.recurse=false -c http.followRedirects=false "$@"; }

resolve_source() {
  local inherited_git ref branch
  require git
  # Discard inherited Git configuration/identity. A caller may be inside a
  # checkout whose local URL rewrites differ from official source, or set
  # TMPDIR inside that checkout.
  for inherited_git in ${!GIT_@}; do unset "$inherited_git"; done
  export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null
  export GIT_TERMINAL_PROMPT=0 GIT_ALLOW_PROTOCOL=https GIT_ASKPASS=/bin/false
  export GIT_CEILING_DIRECTORIES="$work"
  git_safe init -q --bare --template= "$work/lookup"
  ref=$(git_safe -C "$work/lookup" ls-remote --refs "$base.git" refs/heads/main) || die 'Could not resolve official source.'
  IFS=$'\t' read -r revision branch <<< "$ref"
  [[ $revision =~ ^[a-f0-9]{40}$ && $branch == refs/heads/main && $ref == "$revision"$'\t'"$branch" ]] || die 'Invalid source revision.'
}

checkout_source() {
  source_dir="$work/source"
  [[ ${revision:-} =~ ^[a-f0-9]{40}$ && ! -e $source_dir && ! -L $source_dir ]] || die 'Invalid or already prepared source checkout.'
  git_safe init -q --template= "$source_dir"
  git_safe -C "$source_dir" remote add origin "$base.git"
  git_safe -C "$source_dir" fetch --no-tags --depth=1 origin "$revision" || die 'Could not fetch the exact source revision.'
  git_safe -C "$source_dir" checkout -q --detach "$revision" || die 'Could not check out official source.'
  (
    cd "$source_dir"
    [[ $(git rev-parse HEAD) == "$revision" ]] || die 'Source revision mismatch.'
    [[ -f build.sh && ! -L build.sh && -x build.sh ]] || die 'This source revision has no supported build.sh.'
    [[ $(git ls-tree HEAD -- build.sh) == 100755\ blob\ *$'\tbuild.sh' ]] || die 'Source build entrypoint is not tracked.'
  )
}

verify_source_checkout() (
  cd "$source_dir"
  [[ $(git rev-parse HEAD) == "$revision" ]] || die 'Source revision mismatch.'
  # Existing reviewed consumers have exactly one canonical Platform submodule.
  [[ $(git ls-tree -r HEAD | awk '$1 == "160000" {print $4}') == platform ]] || die 'Unexpected source submodules.'
  [[ -f .gitmodules && ! -L .gitmodules ]] || die 'Missing canonical Platform submodule declaration.'
  git config --no-includes --blob HEAD:.gitmodules -z --list |
    cmp -s - <(printf '%s\0' $'submodule.platform.path\nplatform' \
      $'submodule.platform.url\nhttps://github.com/soulsteads/soulsteads-platform') || die 'Unexpected source submodule URL.'
  case "$source_verify" in
    scripts/verify-platform.sh|scripts/verify-platform-source.sh|scripts/verify-platform-checkout.sh) ;;
    *) die 'Unknown product source verification hook.';;
  esac
  [[ -f "$source_verify" && ! -L "$source_verify" ]] || die 'Missing source verification hook.'
  entry=$(git ls-tree HEAD -- "$source_verify")
  [[ $entry == 100755\ blob\ *$'\t'"$source_verify" || $entry == 100644\ blob\ *$'\t'"$source_verify" ]] || die 'Source verification hook is not a tracked regular file.'
  bash "$source_verify"
)
# END Platform source-checkout.sh


# Keep setup inside a complete function definition so a truncated stream
# does not start installing before Bash has parsed the full script.
main() {
mode=release
version=
base=https://github.com/soulsteads/soulsteads-agent-home
source_verify=scripts/verify-platform-checkout.sh
case "${1-}" in
  "") [[ $# == 0 ]] || die 'See --help.' ;;
  --version)
    [[ $# == 2 && $2 =~ ^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ && ${#2} -le 40 ]] || die 'Expected --version vX.Y.Z.'
    version=$2 ;;
  --source) [[ $# == 1 ]] || die 'See --help.'; mode=source ;;
  --installed) [[ $# == 1 ]] || die 'See --help.'; mode=installed ;;
  -h|--help)
    [[ $# == 1 ]] || die 'See --help.'
    cat <<'HELP'
Usage: bash install.sh [--version vX.Y.Z | --source | --installed]

Install the latest stable Agent Home release for your user account.
--version selects an exact published release. For an explicitly selected prerelease
with an incomplete asset set, jq is also required to confirm the official published
wheel and checksum. --source builds official main. No runtime,
model, or login is needed. Requires Python 3.11+, Git, curl, uv and access to
GitHub. Release downloads require sha256sum or shasum; --source also needs
shasum for the pinned build verifier. Creates a private CLI environment under XDG_DATA_HOME (or
~/.local/share) and a no-clobber launcher under SOULSTEADS_BIN_DIR,
XDG_BIN_HOME, or ~/.soulsteads/bin (in that order). Rerun a release installation to update
an installer-owned default launcher. Source/custom installs do not overwrite.
It does not create or change any Homes.

For developer checks, --installed uses the existing CLI on PATH to verify a
disposable example. It does not download or install anything.
HELP
    exit 0 ;;
  *) die 'See --help.' ;;
esac

SECONDS=0
need git
if [[ $mode == installed ]]; then
  need soulsteads
  cli=$(command -v soulsteads)
else
  need curl
  need python3
  if ! command -v uv >/dev/null; then
    printf '%s\n' 'uv is required. Install it and rerun this command:' \
      'https://docs.astral.sh/uv/getting-started/installation/' \
      'Other install options: https://github.com/soulsteads/soulsteads-agent-home/blob/main/docs/installation.md' >&2
    exit 1
  fi
  python=$(command -v python3)
  "$python" -c 'import sys; sys.exit(sys.version_info < (3, 11))' ||
    die 'Python 3.11 or newer is required.'
  data=${XDG_DATA_HOME:-"$HOME/.local/share"}/soulsteads-agent-home
  bin=${SOULSTEADS_BIN_DIR:-${XDG_BIN_HOME:-"$HOME/.soulsteads/bin"}}
  [[ $data == /* && $bin == /* ]] || die 'XDG_DATA_HOME and the bin directory must be absolute paths.'
  launcher="$bin/soulsteads"
  release_upgrade=0
  if [[ $mode == release && $bin == "$HOME/.soulsteads/bin" && -z ${SOULSTEADS_BIN_DIR:-} && -z ${XDG_BIN_HOME:-} ]]; then
    release_upgrade=1
  fi
  if [[ -e $launcher || -L $launcher ]]; then
    [[ $release_upgrade == 1 && -L $launcher ]] || die "Launcher already exists: $launcher (use --installed or choose a separate directory)."
  fi
fi

work=$(mktemp -d "${TMPDIR:-/tmp}/soulsteads-agent-home.XXXXXXXX")
work=$(cd "$work" && pwd -P)
if [[ $mode != installed ]]; then
  install=
  published=0
  cleanup_install() {
    rm -rf -- "$work"
    if [[ $published == 0 && -n $install && -d $install && ! -L $install && -O $install ]]; then
      # A successful atomic publication can precede the shell's outcome
      # assignment (for example, if the shell is interrupted). Retain any
      # release slot that reached publication preparation, or a slot that
      # the canonical launcher currently references. Never remove an active
      # installation just because the caller did not receive its status.
      [[ ! -e $install/release.json && ! -L $install/release.json ]] || return 0
      local target
      if [[ -L $launcher ]]; then
        target=$(readlink "$launcher") || return 0
        [[ $target != "$install/"* ]] || return 0
      fi
      # Remove only the exclusive, unpublished mktemp-created environment.
      rm -rf -- "$install"
    fi
  }
  trap cleanup_install EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
  if [[ $mode == source ]]; then
    resolve_source
    checkout_source
    [[ -f "$source_dir/pyproject.toml" && ! -L "$source_dir/pyproject.toml" ]] || die 'Missing source package manifest.'
    [[ $(git_safe -C "$source_dir" ls-tree HEAD -- pyproject.toml) == 100644\ blob\ *$'\tpyproject.toml' ]] || die 'Source package manifest is not tracked.'
    verify_source_checkout
  else
    select_release_hash
    resolve_tag
    version=${tag#v}
    asset="soulsteads-$version-py3-none-any.whl"
    names=("$asset" "soulsteads-$version.tar.gz")
    if [[ $tag != v0.3.0 ]]; then
      names+=("soulsteads-agent-home-$version-linux-aarch64.tar.gz"
        "soulsteads-agent-home-$version-linux-x86_64.tar.gz"
        "soulsteads-agent-home-$version-macos-arm64.tar.gz"
        "soulsteads-agent-home-$version-macos-x86_64.tar.gz"
        "soulsteads-agent-home_${version}_all.deb")
    fi
    expected_count=${#names[@]}
    expected_names=$'\n'
    for name in "${names[@]}"; do expected_names+="$name"$'\n'; done
    fetch "$work/SHA256SUMS" 65536 30 "$base/releases/download/$tag/SHA256SUMS"
    verify_checksum_manifest "$work/SHA256SUMS"
    fetch "$work/$asset" 268435456 90 "$base/releases/download/$tag/$asset"
    actual=$("${hash_command[@]}" < "$work/$asset")
    [[ ${actual%% *} == "$digest" ]] || die 'Release wheel checksum mismatch; refusing to install.'
  fi
  # The shared executable directory is private and must not resolve through
  # a symlink (including any of its parents). Never chmod an existing path.
  for private_dir in "$bin" "$data"; do
  "$python" - "$private_dir" <<'PY_BIN'
import os
import stat
import sys
from pathlib import Path

target = Path(sys.argv[1])
uid = os.getuid()
if target == Path("/") or ".." in target.parts:
    sys.exit("Unsafe launcher directory.")
for directory in reversed((target, *target.parents)):
    try:
        info = directory.lstat()
    except FileNotFoundError:
        directory.mkdir(mode=0o700)
        info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid not in (uid, 0):
        sys.exit("Launcher directory must not be a symlink or owned by another user.")
    sticky_system_parent = directory != target and info.st_uid == 0 and bool(info.st_mode & stat.S_ISVTX)
    if info.st_mode & 0o022 and not sticky_system_parent:
        sys.exit("Launcher directory and its parents must not be writable by other users.")
if info.st_uid != uid:
    sys.exit("Launcher directory must belong to the installing user.")
PY_BIN
  done
  expected_launcher=null
  if [[ $release_upgrade == 1 ]]; then
    expected_launcher=$("$python" - "$launcher" <<'PY_EXPECTED'
import json, os, stat, sys
from pathlib import Path
path = Path(sys.argv[1])
try:
    info = path.lstat()
except FileNotFoundError:
    print("null")
else:
    if not stat.S_ISLNK(info.st_mode) or info.st_uid != os.getuid():
        sys.exit("Existing launcher is not an installer-owned Agent Home link.")
    print(json.dumps([info.st_dev, info.st_ino, os.readlink(path)]))
PY_EXPECTED
    )
  fi
  install=$(mktemp -d "$data/install.XXXXXXXX")
  install=$(cd "$install" && pwd -P)
  if [[ $mode == source ]]; then
    (
      cd "$source_dir"
      UV_CACHE_DIR="$work/uv-cache" ./build.sh --install-dir "$install"
      [[ -z $(git status --porcelain --untracked-files=no) ]] || die 'Source build changed tracked files.'
    )
    cli="$install/soulsteads"
    [[ -f $cli && ! -L $cli && -x $cli ]] || die 'Source build did not produce the expected launcher.'
    venv="$install/.soulsteads-build-soulsteads-venv"
  else
    venv="$install/venv"
    uv --no-config --no-python-downloads venv --python "$python" "$venv"
    UV_CACHE_DIR="$work/uv-cache" uv --no-config pip install --link-mode copy --python "$venv/bin/python" --no-deps "$work/$asset"
    cli="$venv/bin/soulsteads"
  fi
fi

if [[ $mode != installed ]]; then
  # Older v0.3.0 did not offer --version; verify exact installed wheel
  # metadata rather than silently accepting an unrecognized executable.
  "$cli" --help >/dev/null
  if [[ $mode == release && $tag == v0.3.0 ]]; then
    metadata=$(UV_CACHE_DIR="$work/uv-cache" uv --no-config pip show --python "$venv/bin/python" soulsteads)
    [[ $(printf '%s\n' "$metadata" | grep '^Name: ') == 'Name: soulsteads' &&
       $(printf '%s\n' "$metadata" | grep '^Version: ') == "Version: $version" ]] || die 'Installed wheel identity does not match release.'
    installed_version="soulsteads $version"
  else
    installed_version=$("$cli" --version)
    if [[ $mode == source ]]; then
      [[ $installed_version =~ ^soulsteads\ [0-9]+\.[0-9]+\.[0-9]+$ ]] || die 'Source CLI did not report the expected version.'
      printf 'Source revision: %s\n' "$revision"
    else
      [[ $installed_version == "soulsteads $version" ]] || die "Installed CLI version does not match v$version."
    fi
  fi
  if [[ $release_upgrade == 1 ]]; then
    outcome=$("$python" - "$cli" "$launcher" "$data" "$tag" "$digest" "$work/$asset" "$expected_launcher" <<'PY_RELEASE'
import fcntl
import hashlib
import json
import os
import re
import stat
import sys
import tempfile
from email.parser import BytesParser
from pathlib import Path
from zipfile import ZipFile

cli, launcher, data = map(Path, sys.argv[1:4])
tag, digest, wheel, expected_json = sys.argv[4:]
uid = os.getuid()

def owned(path, directory=False, *, cached=False):
    info = path.lstat()
    if info.st_uid != uid or info.st_mode & 0o022 or not (
        stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode) and (cached or info.st_nlink == 1)
    ):
        sys.exit("Unsafe Agent Home installation; refusing to overwrite.")
    return info

def sha(path):
    owned(path)
    return hashlib.sha256(path.read_bytes()).hexdigest()

def slot_for(target):
    slot = target.parent.parent.parent
    if (slot.parent != data or not re.fullmatch(r"install\.[A-Za-z0-9]{8}", slot.name)
            or target != slot / "venv/bin/soulsteads"):
        sys.exit("Existing launcher is not an Agent Home release slot; refusing to overwrite.")
    for directory in (data, slot, slot / "venv", target.parent, slot / "venv/lib"):
        owned(directory, True)
    owned(slot / "venv/pyvenv.cfg")
    if not owned(target).st_mode & 0o100:
        sys.exit("Agent Home launcher is not executable.")
    candidates = []
    for python_dir in (slot / "venv/lib").glob("python[0-9]*"):
        owned(python_dir, True)
        site = python_dir / "site-packages"
        owned(site, True)
        candidates.extend(site.glob("soulsteads-*.dist-info/METADATA"))
    if len(candidates) != 1:
        sys.exit("Agent Home package identity could not be verified; refusing to overwrite.")
    metadata = candidates[0]
    owned(metadata.parent, True)
    # Historical uv installations hard-linked private cached package files.
    # The launcher, configuration and receipt still require single-link data.
    owned(metadata, cached=True)
    package = BytesParser().parsebytes(metadata.read_bytes())
    if package.get("Name") != "soulsteads" or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", package.get("Version", "")):
        sys.exit("Existing installation is not an Agent Home release; refusing to overwrite.")
    return slot, metadata.parent.parent, package.get("Version")

def matches_wheel(site, *, cached=False):
    # Compare previously verified wheel payload files, without executing the
    # installed CLI. The installer generates its own script and RECORD.
    try:
        with ZipFile(wheel) as archive:
            for entry in archive.infolist():
                if entry.is_dir() or entry.filename.endswith(".dist-info/RECORD"):
                    continue
                rel = Path(entry.filename)
                if rel.is_absolute() or ".." in rel.parts or any(p.endswith(".data") for p in rel.parts):
                    return False
                path = site / rel
                for parent in path.parents:
                    if parent == site:
                        break
                    owned(parent, True)
                owned(path, cached=cached)
                if path.read_bytes() != archive.read(entry):
                    return False
        return True
    except OSError:
        return False

def same_interpreter(previous, selected):
    old_python = previous.parent / "python"
    new_python = selected.parent / "python"
    try:
        return (old_python.is_file() and os.access(old_python, os.X_OK)
                and old_python.samefile(new_python))
    except OSError:
        return False


def receipt_for(target, slot):
    return {"tag": tag, "wheel_sha256": digest, "launcher_sha256": sha(target),
            "venv_config_sha256": sha(slot / "venv/pyvenv.cfg")}


def current():
    try:
        info = launcher.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISLNK(info.st_mode) or info.st_uid != uid:
        sys.exit("Existing launcher is not an installer-owned Agent Home link; refusing to overwrite.")
    return info.st_dev, info.st_ino, Path(os.readlink(launcher))

owned(launcher.parent, True)
fd = os.open(launcher.parent / ".soulsteads-home-install.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
with os.fdopen(fd, "rb") as lock:
    info = os.fstat(lock.fileno())
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != uid or info.st_mode & 0o077:
        sys.exit("Unsafe Agent Home installer lock.")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit("Another Agent Home install is in progress; try again shortly.")
    previous = current()
    observed = None if previous is None else [previous[0], previous[1], str(previous[2])]
    if observed != json.loads(expected_json):
        sys.exit("Agent Home launcher changed during installation; retry.")
    if previous:
        target = previous[2]
        slot, site, previous_version = slot_for(target)
        receipt = slot / "release.json"
        if receipt.exists() or receipt.is_symlink():
            owned(receipt)
            try:
                saved = json.loads(receipt.read_text())
            except (ValueError, OSError):
                sys.exit("Invalid Agent Home release receipt; refusing to overwrite.")
            if (saved == receipt_for(target, slot) and previous_version == tag[1:]
                    and same_interpreter(target, cli) and matches_wheel(site, cached=True)):
                print("unchanged")
                sys.exit(0)
    new_slot, site, version = slot_for(cli)
    if version != tag[1:] or not matches_wheel(site):
        sys.exit("New Agent Home release files did not match the verified wheel.")
    with (new_slot / "release.json").open("x") as receipt:
        json.dump(receipt_for(cli, new_slot), receipt)
    if previous is None:
        os.symlink(cli, launcher)
        print("installed")
    else:
        # Same filesystem, private temporary symlink, exact previous link.
        with tempfile.TemporaryDirectory(prefix=".home-link.", dir=launcher.parent) as scratch:
            staged = Path(scratch) / "soulsteads"
            os.symlink(cli, staged)
            if current() != previous:
                sys.exit("Agent Home launcher changed during installation; retry.")
            os.replace(staged, launcher)
        print("replaced")
PY_RELEASE
    )
  else
    "$python" - "$cli" "$launcher" <<'PY'
import os
import sys

try:
    os.symlink(sys.argv[1], sys.argv[2])
except FileExistsError:
    sys.exit("Launcher exists; refusing to overwrite it.")
PY
    outcome=installed
  fi
  if [[ $outcome != unchanged ]]; then published=1; fi
  cli=$launcher
  case "$outcome" in
    unchanged) printf 'Already installed: %s (%s)\n' "$cli" "$installed_version" ;;
    replaced) printf 'Updated CLI: %s (%s)\n' "$cli" "$installed_version" ;;
    installed) printf 'Installed CLI: %s (%s)\n' "$cli" "$installed_version" ;;
    *) die 'Unexpected installer publication result.' ;;
  esac
  case ":$PATH:" in
    *":$bin:"*) ;;
    *) printf 'To use soulsteads from this shell: export PATH=%q:$PATH\n' "$bin" ;;
  esac
  if [[ $outcome == installed ]]; then
    printf 'Next: %q --agents-dir %q create my-agent --runtime opencode\n' "$cli" "$HOME/.soulsteads/home/agents"
  else
    printf 'Existing Homes were not changed.\nNext: %q --help\n' "$cli"
  fi
  return
fi

"$cli" create helper --runtime opencode --path "$work/helper"
report="$work/verification.json"
if "$cli" verify "$work/helper" > "$report"; then
  :
else
  status=$?
  cat -- "$report" >&2
  exit "$status"
fi
printf 'Example home: %s\n' "$work/helper"
if command -v python3 >/dev/null; then
  python3 - "$report" <<'PY_STATUS'
import json
import sys

try:
    with open(sys.argv[1], encoding="utf-8") as report:
        status = json.load(report).get("status")
except (OSError, ValueError, AttributeError):
    status = None

if status == "needs-review":
    print("Offline checks: needs review. See the report for what was not checked.")
elif status == "passed":
    print("Offline checks: passed. No agent runtime or model login was tested.")
PY_STATUS
fi
printf 'Full offline verification report: %s\n' "$report"
printf 'Verify again: %q verify %q\n' "$cli" "$work/helper"
printf 'Quickstart completed in %s seconds (elapsed).\n' "$SECONDS"
}

main "$@"
