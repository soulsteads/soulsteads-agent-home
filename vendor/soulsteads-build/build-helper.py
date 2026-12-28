#!/usr/bin/env python3
"""Explicit build artifact installation and Cargo output selection.

No downloads, privilege changes, service actions or replacement of existing
files. The caller controls the destination and keeps its ancestry stable.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import stat
import sys


class Refused(ValueError):
    pass


def directory(path):
    """Open the lexical absolute directory, refusing symlink components."""
    absolute = Path(os.path.abspath(path))
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open("/", flags)
    try:
        for part in absolute.parts[1:]:
            try:
                child = os.open(part, flags, dir_fd=fd)
            except FileNotFoundError:
                try:
                    os.mkdir(part, 0o755, dir_fd=fd)
                except FileExistsError:
                    pass
                child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        return fd
    except BaseException:
        os.close(fd)
        raise


def regular_fd(path, *, dir_fd=None):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise Refused("Artifact must be a regular file")
        return fd
    except BaseException:
        os.close(fd)
        raise


def fingerprint(fd):
    os.lseek(fd, 0, os.SEEK_SET)
    digest = hashlib.sha256()
    while True:
        chunk = os.read(fd, 1024 * 1024)
        if not chunk:
            break
        digest.update(chunk)
    return digest.digest()


def existing_matches(destination, name, candidate, mode):
    try:
        fd = regular_fd(name, dir_fd=destination)
    except FileNotFoundError:
        return False
    try:
        meta = os.fstat(fd)
        if (stat.S_IMODE(meta.st_mode) != mode or meta.st_nlink != 1
                or fingerprint(fd) != fingerprint(candidate)):
            raise Refused("Existing destination differs; refusing replacement")
        return True
    finally:
        os.close(fd)


def install(path, source, name, mode_text):
    if (not name or name in (".", "..") or name != os.path.basename(name)
            or "\x00" in name or mode_text not in ("0755", "0644")):
        raise Refused("Invalid artifact name or mode")
    mode = int(mode_text, 8)
    source_fd = regular_fd(source)
    try:
        destination = directory(path)
        try:
            stage = ".soulsteads-build-" + secrets.token_hex(16)
            candidate = os.open(stage, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                                0o600, dir_fd=destination)
            try:
                with os.fdopen(os.dup(source_fd), "rb") as inp, os.fdopen(os.dup(candidate), "wb") as out:
                    shutil.copyfileobj(inp, out)
                os.fchmod(candidate, mode)
                os.fsync(candidate)
                if not existing_matches(destination, name, candidate, mode):
                    try:
                        os.link(stage, name, src_dir_fd=destination, dst_dir_fd=destination,
                                follow_symlinks=False)
                    except FileExistsError:
                        if not existing_matches(destination, name, candidate, mode):
                            raise Refused("Destination changed during installation")
            finally:
                os.close(candidate)
                os.unlink(stage, dir_fd=destination)
        finally:
            os.close(destination)
    finally:
        os.close(source_fd)
    print(f"Installed or already identical: {os.path.join(path, name)}")


def cargo_executable(name):
    found = set()
    success = False
    for line in sys.stdin:
        item = json.loads(line)
        if item.get("reason") == "compiler-message":
            rendered = item.get("message", {}).get("rendered")
            if rendered:
                print(rendered, file=sys.stderr, end="")
        elif item.get("reason") == "compiler-artifact":
            target = item.get("target", {})
            executable = item.get("executable")
            if target.get("name") == name and "bin" in target.get("kind", []) and executable:
                found.add(executable)
        elif item.get("reason") == "build-finished":
            success = item.get("success") is True
    if not success or len(found) != 1:
        raise Refused("Expected one successful exact Cargo executable artifact")
    print(found.pop())


def cargo_package(name):
    data = json.load(sys.stdin)
    packages = [p for p in data["packages"] if p["name"] == name]
    if len(packages) != 1:
        raise Refused("Expected one exact Cargo source package")
    package = packages[0]
    artifact = Path(data["target_directory"]) / "package" / f"{name}-{package['version']}.crate"
    # The installer independently refuses symlinks/nonregular artifacts.
    print(artifact)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare-dir")
    prepare.add_argument("directory")
    copy = commands.add_parser("install")
    copy.add_argument("directory")
    copy.add_argument("source")
    copy.add_argument("name")
    copy.add_argument("mode")
    for command in ("cargo-executable", "cargo-package"):
        sub = commands.add_parser(command)
        sub.add_argument("name")
    args = parser.parse_args()
    try:
        if args.command == "prepare-dir":
            os.close(directory(args.directory))
        elif args.command == "install":
            install(args.directory, args.source, args.name, args.mode)
        elif args.command == "cargo-executable":
            cargo_executable(args.name)
        else:
            cargo_package(args.name)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Build artifact refused: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
