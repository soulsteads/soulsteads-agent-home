# Shared developer build adapter for Python source distributions and wheels.
# Source after build-common.sh; call from the product's source root.
platform_build_python_package() {
    local stem="$1" cli="$2" python version wheel sdist venv target output digest
    python=$(command -v "${PYTHON:-python3}") || return
    version=$("$python" -I -c 'import re, sys, tomllib
if sys.version_info < (3, 11):
    sys.exit("Python 3.11 or newer is required")
with open("pyproject.toml", "rb") as f:
    version = tomllib.load(f)["project"]["version"]
if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
    sys.exit("Expected a stable source package version")
print(version)') || return
    case "$stem" in ''|*[!a-z0-9_]*) return 2 ;; esac
    case "$cli" in ''|*[!a-z0-9-]*) return 2 ;; esac
    if ! command -v uv >/dev/null; then
        printf '%s\n' 'uv is required to build the Python package.' >&2
        return 1
    fi
    output="$(pwd -P)/dist"
    wheel="$output/$stem-$version-py3-none-any.whl"
    sdist="$output/$stem-$version.tar.gz"
    python3 "$PLATFORM_BUILD_HELPER" prepare-dir "$output" || return
    # The build directory is generated output; existing regular artifacts can
    # be rebuilt, but never follow a link or replace a special file there.
    "$python" -I - "$wheel" "$sdist" <<'PY_OUTPUT' || return
import os, stat, sys
from pathlib import Path
for path in map(Path, sys.argv[1:]):
    try:
        info = path.lstat()
    except FileNotFoundError:
        continue
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
            or info.st_nlink != 1 or info.st_mode & 0o022):
        sys.exit("Unsafe generated package output; refusing build.")
PY_OUTPUT
    # A stable developer-build timestamp lets identical source wheels be
    # recognized on a repeated installation; callers may override it.
    SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-315532800}" \
        uv --no-config --no-python-downloads build --python "$python" --out-dir "$output" || return
    [ -f "$wheel" ] && [ ! -L "$wheel" ] && [ -f "$sdist" ] && [ ! -L "$sdist" ] || return 1
    "$python" -I -B scripts/verify-platform-components.py --wheel "$wheel" --sdist "$sdist" || return
    if [ -z "${PLATFORM_BUILD_INSTALL_DIR:-}" ]; then
        return 0
    fi
    platform_build_prepare_install_dir || return
    venv="$PLATFORM_BUILD_INSTALL_DIR/.soulsteads-build-$cli-venv"
    target="$PLATFORM_BUILD_INSTALL_DIR/$cli"
    digest=$("$python" -I -c 'import hashlib, sys
with open(sys.argv[1], "rb") as f:
    print(hashlib.file_digest(f, "sha256").hexdigest())' "$wheel") || return
    if [ -e "$target" ] || [ -L "$target" ] || [ -e "$venv" ] || [ -L "$venv" ]; then
        # Read-only repeat check. Do not execute or repair an existing venv;
        # this marker identifies the wheel, not arbitrary installed state.
        if "$python" -I - "$venv" "$target" "$cli" "$digest" <<'PY_REPEAT'
import os, stat, sys
from pathlib import Path
venv, target, cli, digest = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4]
try:
    for directory in (venv, venv / "bin"):
        info = directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o022:
            raise ValueError()
    marker = venv / ".soulsteads-build-wheel.sha256"
    source = venv / "bin" / cli
    def read_file(path, limit, mode=None):
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or info.st_nlink != 1 or info.st_mode & 0o022
                    or info.st_size > limit
                    or (mode is not None and stat.S_IMODE(info.st_mode) != mode)):
                raise ValueError()
            data = stream.read(limit + 1)
            if len(data) != info.st_size:
                raise ValueError()
            return data
    if (read_file(marker, 65) != (digest + "\n").encode("ascii")
            or read_file(source, 65536) != read_file(target, 65536, 0o755)):
        raise ValueError()
except (OSError, ValueError):
    sys.exit(1)
PY_REPEAT
        then
            printf '%s\n' "Already installed from the same wheel: $target"
            return 0
        fi
        printf '%s\n' 'A different launcher or environment already exists; choose a new installation directory.' >&2
        return 1
    fi
    # Reserve the directory first, without reusing an existing environment.
    mkdir -m 700 -- "$venv" || return
    if ! uv --no-config --no-python-downloads venv --python "$python" "$venv" ||
       ! uv --no-config --no-python-downloads pip install --python "$venv/bin/python" --link-mode copy "$wheel" ||
       ! "$venv/bin/$cli" --help >/dev/null ||
       [ "$("$venv/bin/$cli" --version)" != "$cli $version" ] ||
       ! (umask 077; set -C; printf '%s\n' "$digest" > "$venv/.soulsteads-build-wheel.sha256") ||
       ! platform_build_install_file "$venv/bin/$cli" "$cli" 0755; then
        printf '%s\n' "Installation did not complete; inspect the private environment at $venv. No existing environment was replaced." >&2
        return 1
    fi
    "$target" --version
}
