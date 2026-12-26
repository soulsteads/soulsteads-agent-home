#!/usr/bin/env bash
set -euo pipefail
umask 077

die() { printf '%s\n' "$*" >&2; exit 1; }
need() { command -v "$1" >/dev/null || die "Required command not found: $1"; }

# Keep setup inside a complete function definition so a truncated stream
# does not start installing before Bash has parsed the full script.
main() {
mode=release
case "${1-}" in
  "") [[ $# == 0 ]] || die 'See --help.' ;;
  --installed) [[ $# == 1 ]] || die 'See --help.'; mode=installed ;;
  -h|--help)
    [[ $# == 1 ]] || die 'See --help.'
    cat <<'HELP'
Usage: bash install.sh [--installed]

Install the pinned Agent Home release for your user account. No runtime,
model, or login is needed. Requires Python 3.11+, Git, curl, uv and access to
GitHub. Creates a private CLI environment under XDG_DATA_HOME (or
~/.local/share) and a no-clobber launcher under SOULSTEADS_BIN_DIR,
XDG_BIN_HOME, or ~/.soulsteads/bin (in that order).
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
  [[ ! -e $launcher && ! -L $launcher ]] || die "Launcher already exists: $launcher (use --installed or choose a separate SOULSTEADS_BIN_DIR or XDG_BIN_HOME)."
fi

work=$(mktemp -d "${TMPDIR:-/tmp}/soulsteads-agent-home.XXXXXXXX")
work=$(cd "$work" && pwd -P)
if [[ $mode == release ]]; then
  trap 'rm -rf -- "$work"' EXIT
  version='0.4.0'
  asset="soulsteads-${version}-py3-none-any.whl"
  expected='6074b83e402ce5f70984a3ecde6ce27cec0a7898c8a47e9dc719b6e457efb27e'
  curl --proto '=https' --proto-redir '=https' --fail --silent --show-error --location \
    --connect-timeout 15 --max-time 90 \
    "https://github.com/soulsteads/soulsteads-agent-home/releases/download/v$version/$asset" \
    --output "$work/$asset"
  "$python" - "$work/$asset" "$expected" <<'PY'
import hashlib
import sys

with open(sys.argv[1], "rb") as artifact:
    actual = hashlib.file_digest(artifact, "sha256").hexdigest()
if actual != sys.argv[2]:
    sys.exit("Release wheel checksum mismatch; refusing to install.")
PY
  # The shared executable directory is private and must not resolve through
  # a symlink (including any of its parents). Never chmod an existing path.
  "$python" - "$bin" <<'PY_BIN'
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
  mkdir -p -- "$data"
  install=$(mktemp -d "$data/install.XXXXXXXX")
  install=$(cd "$install" && pwd -P)
  uv --no-config --no-python-downloads venv --python "$python" "$install/venv"
  UV_CACHE_DIR="$work/uv-cache" uv --no-config pip install --python "$install/venv/bin/python" --no-deps "$work/$asset"
  cli="$install/venv/bin/soulsteads"
fi

if [[ $mode == release ]]; then
  # Check the installed executable and its reported version before publishing the launcher.
  "$cli" --help >/dev/null
  installed_version=$("$cli" --version)
  [[ $installed_version == "soulsteads $version" ]] || die "Installed CLI version does not match v$version."
  "$python" - "$cli" "$launcher" <<'PY'
import os
import sys

try:
    os.symlink(sys.argv[1], sys.argv[2])
except FileExistsError:
    sys.exit("Launcher exists; refusing to overwrite it.")
PY
  cli=$launcher
  printf 'Installed CLI: %s (%s)\n' "$cli" "$installed_version"
  case ":$PATH:" in
    *":$bin:"*) ;;
    *) printf 'To use soulsteads from this shell: export PATH=%q:$PATH\n' "$bin" ;;
  esac
  printf 'Next: %q --agents-dir %q create my-agent --runtime opencode\n' "$cli" "$HOME/.soulsteads/home/agents"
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
