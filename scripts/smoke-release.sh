#!/usr/bin/env bash
set -euo pipefail
umask 077

version=${1:?expected version}
wheel=${2:?wheel}
sdist=${3:?source distribution}
archive=${4:?platform archive}
root=$(cd -- "$(dirname -- "$0")/.." && pwd -P)
python=${PYTHON:-python3}
# macOS can expose its temporary directory through the /var symlink.
temp_root=$(cd -- "${TMPDIR:-/tmp}" && pwd -P)
work=$(mktemp -d "$temp_root/agent-home-smoke.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
unset PYTHONPATH
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null

"$python" -I - "$root" "$wheel" "$sdist" <<'PY'
from pathlib import Path
import sys
import tarfile
import zipfile

root, wheel, sdist = map(Path, sys.argv[1:])
with zipfile.ZipFile(wheel) as binary, tarfile.open(sdist) as source:
    for notice in ("LICENSE", "NOTICE"):
        expected = (root / notice).read_bytes()
        wheel_notice, = [entry for entry in binary.namelist() if entry.endswith(f".dist-info/licenses/{notice}")]
        source_notice, = [entry for entry in source.getmembers() if entry.name.split("/")[1:] == [notice]]
        if binary.read(wheel_notice) != expected or source.extractfile(source_notice).read() != expected:
            raise SystemExit(f"Package notice does not match {notice}")
PY

archive_name=${archive##*/}
tar -xzf "$archive" -C "$work"
bundle="$work/${archive_name%.tar.gz}"
cmp "$root/LICENSE" "$bundle/LICENSE"
cmp "$root/NOTICE" "$bundle/NOTICE"

# Run the installed entry points from outside the source tree in disposable homes.
cd "$work"
verify_cli() {
    local cli=$1 expected=$2 agent=$3
    if [[ -n "$expected" ]]; then
        test "$("$cli" --version)" = "soulsteads $expected"
    fi
    "$cli" --help >/dev/null
    "$cli" create release-smoke --runtime opencode --path "$agent" --no-skills
    "$cli" verify "$agent"
    test -s "$agent/soulsteads.json"
    test "$(git -C "$agent" rev-list --count HEAD)" = 1
    test -z "$(git -C "$agent" status --porcelain)"
    test -z "$(git -C "$agent" remote)"
}
for kind in wheel sdist; do
    if [[ $kind == wheel ]]; then asset=$wheel; else asset=$sdist; fi
    venv="$work/$kind-venv"
    uv venv --python "$python" "$venv"
    uv pip install --python "$venv/bin/python" --no-deps "$asset"
    mkdir -m 700 "$work/$kind-home"
    export HOME="$work/$kind-home"
    verify_cli "$venv/bin/soulsteads" "$version" "$HOME/agent"
done
mkdir -m 700 "$work/archive-home"
export HOME="$work/archive-home"
bash "$bundle/install.sh" "$work/archive-venv"
verify_cli "$work/archive-venv/bin/soulsteads" "$version" "$HOME/agent"
if bash "$bundle/install.sh" "$work/archive-venv"; then exit 1; fi
test "$("$work/archive-venv/bin/soulsteads" --version)" = "soulsteads $version"

verify_upgrade() (
    old_wheel=$1 previous_version=$2 version_flag=$3
    mkdir -m 700 "$work/upgrade-$previous_version-home"
    export HOME="$work/upgrade-$previous_version-home"
    upgrade="$work/upgrade-$previous_version-venv"
    cli="$upgrade/bin/soulsteads"
    uv venv --python "$python" "$upgrade"
    uv pip install --python "$upgrade/bin/python" --no-deps --no-index "$old_wheel"
    "$upgrade/bin/python" -I -c 'from importlib.metadata import version; import sys; assert version("soulsteads") == sys.argv[1]' "$previous_version"
    verify_cli "$cli" "$version_flag" "$HOME/agent"
    head=$(git -C "$HOME/agent" rev-parse HEAD)
    uv pip install --python "$upgrade/bin/python" --upgrade --no-deps --no-index "$wheel"
    test "$("$cli" --version)" = "soulsteads $version"
    "$cli" verify "$HOME/agent"
    test "$(git -C "$HOME/agent" rev-parse HEAD)" = "$head"
    test -z "$(git -C "$HOME/agent" status --porcelain)"
    printf 'Verified upgrade from %s to %s with unchanged Home history.\n' "$previous_version" "$version"
)

if [[ -n ${PREVIOUS_WHEEL:-} ]]; then
    # The published v0.3.0 wheel predates the CLI version flag.
    verify_upgrade "$PREVIOUS_WHEEL" 0.3.0 ''
fi
if [[ -n ${PREVIOUS_STABLE_WHEEL:-} ]]; then
    verify_upgrade "$PREVIOUS_STABLE_WHEEL" 0.4.0 0.4.0
fi
