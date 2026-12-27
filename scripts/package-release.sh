#!/usr/bin/env bash
set -euo pipefail
umask 022

root=$(cd -- "$(dirname -- "$0")/.." && pwd -P)
cd "$root"
out=${1:?output directory}
mkdir -- "$out"
out=$(cd -- "$out" && pwd -P)
python=${PYTHON:-python3}
export PYTHON="$python"
version=$("$python" -c 'import tomllib; print(tomllib.load(open("pyproject.toml","rb"))["project"]["version"])')
[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
case "$(uname -s):$(uname -m)" in
    Linux:x86_64) platform=linux-x86_64 ;;
    Linux:aarch64|Linux:arm64) platform=linux-aarch64 ;;
    Darwin:x86_64) platform=macos-x86_64 ;;
    Darwin:arm64) platform=macos-arm64 ;;
    *) printf '%s\n' 'Unsupported release host.' >&2; exit 2 ;;
esac
[[ ${RELEASE_PLATFORM:-$platform} == "$platform" ]]

work=$(mktemp -d "${TMPDIR:-/tmp}/agent-home-release.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
name="soulsteads-agent-home-$version-$platform"
bundle="$work/$name"
mkdir "$bundle"
uv build --python "$python" --out-dir "$work/dist"
wheel="$work/dist/soulsteads-$version-py3-none-any.whl"
sdist="$work/dist/soulsteads-$version.tar.gz"
test -s "$wheel"
test -s "$sdist"
"$python" -I -B scripts/verify-platform-components.py --wheel "$wheel" --sdist "$sdist"
install -m 0644 LICENSE NOTICE "$wheel" "$bundle/"
install -m 0755 scripts/install-release-archive.sh "$bundle/install.sh"
printf '%s\n' "$platform" > "$bundle/TARGET"
archive="$out/$name.tar.gz"
tar -czf "$archive" -C "$work" "$name"

deb=
if [[ $platform == linux-* ]]; then
    deb=$(scripts/build-deb.sh --out-dir "$work/debian")
    test "$deb" = "$work/debian/soulsteads-agent-home_${version}_all.deb"
    test "$(dpkg-deb -f "$deb" Architecture)" = all
    test "$(dpkg-deb -f "$deb" Version)" = "$version"
    dpkg-deb -x "$deb" "$work/extracted-deb"
    cmp NOTICE "$work/extracted-deb/usr/share/doc/soulsteads-agent-home/NOTICE"
    dpkg-deb --ctrl-tarfile "$deb" | tar -tf - > "$work/deb-control"
    if grep -Eq '(^|/)(preinst|postinst|prerm|postrm)$' "$work/deb-control"; then exit 1; fi
fi

scripts/smoke-release.sh "$version" "$wheel" "$sdist" "$archive"
if [[ -n "$deb" ]]; then
    cp "$deb" "$out/"
fi
if [[ $platform == linux-x86_64 ]]; then
    cp "$wheel" "$sdist" "$out/"
fi
