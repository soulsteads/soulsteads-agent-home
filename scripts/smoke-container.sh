#!/bin/sh
# shellcheck disable=SC2016 # Run quoted commands inside the image.
# Run the installed CLI against disposable private state with no external network.
set -eu
engine=${1:-docker}
image=${2:-localhost/soulsteads-agent-home:smoke}
suffix=$(od -An -N 8 -tx1 /dev/urandom | tr -d " \n")
volume=$("$engine" volume create "soulsteads-smoke-$suffix")
trap '"$engine" volume rm "$volume" >/dev/null' EXIT
run() {
    "$engine" run --rm --network none --read-only --tmpfs /tmp --cap-drop ALL \
        --security-opt no-new-privileges --mount "type=volume,source=$volume,target=/data" "$@"
}
run --entrypoint sh "$image" -ec '
    test "$(id -u)" = 10001 && test -w /data && test -r /usr/share/doc/soulsteads-agent-home/NOTICE
'
run "$image" --version
# Creating a Home does not import the project launch adapters.
run --entrypoint python3 "$image" -I -B -c '
import sys
sys.path.insert(0, "/opt/agent-home")
from soulsteads.project_adapters import claude, codex, context, opencode, resources
'
run "$image" --agents-dir /data/agents create example --runtime opencode
run "$image" --agents-dir /data/agents verify example --format text | grep -F "Home checks (offline): passed"
run "$image" --agents-dir /data/agents log example | grep -F "Initialize agent home"
run --entrypoint sh "$image" -ec '
    test -s /data/agents/example/SOUL.md
    test -s /data/agents/example/soulsteads.json
    test -d /data/agents/example/workspace
'
if run "$image" --agents-dir /data/agents create example --runtime opencode >/dev/null 2>&1; then
    echo "Duplicate Home creation unexpectedly succeeded" >&2
    exit 1
fi
