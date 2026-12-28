#!/usr/bin/env bash
set -euo pipefail
root=$(cd -P -- "$(dirname -- "$0")" && pwd)
(
    cd "$root/vendor"
    printf '%s  %s\n' '4b3dcabaee0ef58d5ce4a9ffea8c30dd4b685110c2cfbe6e6a458d7e176138b1' soulsteads-build.sha256 | shasum -a 256 -c - >/dev/null
    shasum -a 256 -c soulsteads-build.sha256 >/dev/null
)
source "$root/vendor/soulsteads-build/build-common.sh"
source "$root/vendor/soulsteads-build/build-python.sh"
platform_build_parse "$@"
if [ "$PLATFORM_BUILD_HELP" = 1 ]; then
    cat <<'HELP'
Usage: ./build.sh [--install-dir PATH]
Build the Agent Home wheel and source distribution in dist/ using Python 3.11+ and uv.
uv retains its dependency cache; package artifacts are rebuilt on each invocation.
--install-dir PATH installs a private environment and the soulsteads launcher directly in PATH.
No install, agent Home creation or service action by default. Existing installations are not replaced.
HELP
    exit 0
fi
cd "$root"
platform_build_python_package soulsteads soulsteads
