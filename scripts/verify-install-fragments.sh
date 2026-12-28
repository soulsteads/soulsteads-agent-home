#!/usr/bin/env bash
# Verify the generated standalone install.sh against exact public Platform fragments.
set -euo pipefail
root=$(cd -P -- "$(dirname -- "$0")/.." && pwd)
commit=147755eab640fb8271acab05cb8f6dd97f81062c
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
verify_fragment release-resolver.sh e2fb825473d2aad142f7e9c5cc386e8053cc7bba67ad2c8e7e69ee51d98be7e1
verify_fragment source-checkout.sh 16c459a6d99ca6c982c7a61403f3f0560c1cb3d1be1cb4a9e78d374a55908e23
