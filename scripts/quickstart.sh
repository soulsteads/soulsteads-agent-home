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
Usage: bash scripts/quickstart.sh [--installed]

Create and verify a disposable Agent Home. No harness, model, or login needed.
Default: download and verify the pinned release wheel; needs Python 3.11+,
Git, curl, uv, and network access to GitHub. --installed uses a soulsteads
command on PATH without downloading or installing anything.

The demo and its private virtual environment are kept in a fresh temporary
directory. Existing agent homes and global packages are not changed.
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
  need uv
  python=$(command -v python3)
  "$python" -c 'import sys; sys.exit(sys.version_info < (3, 11))' ||
    die 'Python 3.11 or newer is required.'
fi

work=$(mktemp -d "${TMPDIR:-/tmp}/soulsteads-agent-home.XXXXXXXX")
work=$(cd "$work" && pwd -P)
printf 'Private demo directory: %s\n' "$work"
if [[ $mode == release ]]; then
  asset='soulsteads-0.3.0-py3-none-any.whl'
  expected='6561dcc75b637e4b995ccadd49d9e88997e8753c5ed66416e04f8d446f0c5546'
  curl --proto '=https' --proto-redir '=https' --fail --silent --show-error --location \
    --connect-timeout 15 --max-time 90 \
    "https://github.com/soulsteads/soulsteads-agent-home/releases/download/v0.3.0/$asset" \
    --output "$work/$asset"
  "$python" - "$work/$asset" "$expected" <<'PY'
import hashlib
import sys

with open(sys.argv[1], "rb") as artifact:
    actual = hashlib.file_digest(artifact, "sha256").hexdigest()
if actual != sys.argv[2]:
    sys.exit("Release wheel checksum mismatch; refusing to install.")
PY
  uv --no-config --no-python-downloads venv --python "$python" "$work/venv"
  UV_CACHE_DIR="$work/uv-cache" uv --no-config pip install --python "$work/venv/bin/python" --no-deps "$work/$asset"
  cli="$work/venv/bin/soulsteads"
fi

"$cli" create helper --runtime opencode --path "$work/helper"
"$cli" verify "$work/helper"
printf 'Verified home: %s\n' "$work/helper"
printf 'Verify again: %q verify %q\n' "$cli" "$work/helper"
printf 'Quickstart completed in %s seconds (elapsed).\n' "$SECONDS"
}

main "$@"
