# Shared Bash 3.2-compatible developer build contract.
# Source this fixed reviewed file from a product's root build.sh.
# No build, install or filesystem change occurs merely by sourcing it.
PLATFORM_BUILD_HELPER="$(cd -P -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/build-helper.py"

platform_build_parse() {
    PLATFORM_BUILD_INSTALL_DIR=
    PLATFORM_BUILD_INSTALL_NAME=
    PLATFORM_BUILD_HELP=0
    while [ "$#" -gt 0 ]; do
        case "$1" in
            --help|-h)
                if [ "$PLATFORM_BUILD_HELP" = 1 ]; then
                    printf '%s\n' 'Duplicate --help' >&2
                    return 2
                fi
                PLATFORM_BUILD_HELP=1
                shift
                ;;
            --install-dir)
                if [ -n "$PLATFORM_BUILD_INSTALL_DIR" ] || [ "$#" -lt 2 ] || [ -z "$2" ]; then
                    printf '%s\n' 'Specify --install-dir PATH once' >&2
                    return 2
                fi
                case "$2" in
                    -*) printf '%s\n' 'Use an absolute path or ./ for a directory beginning with -' >&2; return 2 ;;
                    /*) PLATFORM_BUILD_INSTALL_DIR="$2" ;;
                    *) PLATFORM_BUILD_INSTALL_DIR="$(pwd -P)/$2" ;;
                esac
                shift 2
                ;;
            *) printf '%s\n' 'Unknown build option; use --help' >&2; return 2 ;;
        esac
    done
}

platform_build_require_install() {
    if [ -z "${PLATFORM_BUILD_INSTALL_DIR:-}" ]; then
        printf '%s\n' 'Installation requires --install-dir PATH' >&2
        return 2
    fi
    if ! command -v python3 >/dev/null; then
        printf '%s\n' 'Python 3 is required for explicit artifact installation' >&2
        return 1
    fi
}

platform_build_prepare_install_dir() {
    platform_build_require_install || return
    python3 "$PLATFORM_BUILD_HELPER" prepare-dir "$PLATFORM_BUILD_INSTALL_DIR"
}

platform_build_install_file() {
    platform_build_require_install || return
    python3 "$PLATFORM_BUILD_HELPER" install "$PLATFORM_BUILD_INSTALL_DIR" "$1" "$2" "${3:-0755}"
}

# Keep Cargo's own configured target directory, target triple and cache.
platform_build_cargo_binary() {
    local name="$1" artifact
    shift
    if [ -z "${PLATFORM_BUILD_INSTALL_DIR:-}" ]; then
        CARGO_INCREMENTAL="${CARGO_INCREMENTAL-1}" cargo build --locked --release --bin "$name" "$@"
        return
    fi
    platform_build_require_install || return
    artifact=$(
        set -o pipefail
        CARGO_INCREMENTAL="${CARGO_INCREMENTAL-1}" cargo build --locked --release --bin "$name" "$@" --message-format=json-render-diagnostics |
            python3 "$PLATFORM_BUILD_HELPER" cargo-executable "$name"
    ) || return
    platform_build_install_file "$artifact" "${PLATFORM_BUILD_INSTALL_NAME:-$name}" 0755
}

# SDKs install a verified Cargo source package, not an imaginary CLI.
platform_build_cargo_library() {
    local package="$1" artifact
    shift
    CARGO_INCREMENTAL="${CARGO_INCREMENTAL-1}" cargo build --locked --release --lib --package "$package" "$@" || return
    if [ -z "${PLATFORM_BUILD_INSTALL_DIR:-}" ]; then
        return 0
    fi
    platform_build_require_install || return
    cargo package --locked --package "$package" "$@" || return
    artifact=$(
        set -o pipefail
        cargo metadata --locked --no-deps --format-version 1 |
            python3 "$PLATFORM_BUILD_HELPER" cargo-package "$package"
    ) || return
    platform_build_install_file "$artifact" "${artifact##*/}" 0644
}
