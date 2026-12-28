#!/usr/bin/env bash
# Verify the generated standalone install.sh against exact public Platform fragments.
set -euo pipefail
root=$(cd -P -- "$(dirname -- "$0")/.." && pwd)
commit=3e17c0f9440ac65643f5184431249c865fe5781a
verify_fragment() {
  local fragment=$1 expected=$2 sum
  sum=$(awk -v first="# BEGIN Platform $fragment ($commit)" -v last="# END Platform $fragment" '
    $0 == first { if (++starts != 1 || active) exit 1; active=1; next }
    $0 == last { if (++ends != 1 || !active) exit 1; active=0; next }
    active { print }
    END { if (starts != 1 || ends != 1 || active) exit 1 }
  ' "$root/install.sh" | shasum -a 256)
  [[ ${sum%% *} == "$expected" ]]
}
verify_fragment release-resolver.sh 397090eecea873aa552eb1f0c505f315200abd9211460a309a626cdab20faee5
verify_fragment source-checkout.sh 16c459a6d99ca6c982c7a61403f3f0560c1cb3d1be1cb4a9e78d374a55908e23
