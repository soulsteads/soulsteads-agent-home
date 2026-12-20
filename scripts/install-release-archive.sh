#!/usr/bin/env bash
set -euo pipefail
umask 077

prefix=${1:?absolute path to a new private installation directory}
case "$prefix" in
    /*) ;;
    *) printf '%s\n' 'Use an absolute installation path.' >&2; exit 2 ;;
esac
bundle=$(cd -- "$(dirname -- "$0")" && pwd -P)
case "$(uname -s):$(uname -m)" in
    Linux:x86_64) host=linux-x86_64 ;;
    Linux:aarch64|Linux:arm64) host=linux-aarch64 ;;
    Darwin:x86_64) host=macos-x86_64 ;;
    Darwin:arm64) host=macos-arm64 ;;
    *) printf '%s\n' 'Unsupported release host.' >&2; exit 2 ;;
esac
if [[ $(cat "$bundle/TARGET") != "$host" ]]; then
    printf 'Choose the Agent Home archive for %s.\n' "$host" >&2
    exit 2
fi

python=${PYTHON:-python3}
"$python" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else "Agent Home requires Python 3.11 or newer.")'
wheels=("$bundle"/soulsteads-*-py3-none-any.whl)
[[ ${#wheels[@]} == 1 && -f ${wheels[0]} && ! -L ${wheels[0]} ]]
mkdir -- "$prefix"
installed=false
trap 'if [[ $installed == false ]]; then rm -rf -- "$prefix"; fi' EXIT
"$python" -m venv "$prefix"
"$prefix/bin/python" -I -m pip --isolated install --disable-pip-version-check --no-index --no-deps "${wheels[0]}"
"$prefix/bin/soulsteads" --version
installed=true
