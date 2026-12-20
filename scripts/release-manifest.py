#!/usr/bin/env python3
"""Collect one exact Agent Home release asset set from native jobs."""

import argparse
import hashlib
from pathlib import Path
import re
import shutil

PLATFORMS = {
    "linux-x86_64": "ubuntu-24.04",
    "linux-aarch64": "ubuntu-24.04-arm",
    "macos-arm64": "macos-15",
    "macos-x86_64": "macos-15-intel",
}


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def collect(version, artifacts, output):
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("Expected a stable Agent Home version")

    expected_dirs = {f"agent-home-{runner}" for runner in PLATFORMS.values()}
    if {entry.name for entry in artifacts.iterdir()} != expected_dirs:
        raise ValueError("Expected exactly four Agent Home native artifact directories")

    payloads = {}
    deb_name = f"soulsteads-agent-home_{version}_all.deb"
    for platform, runner in PLATFORMS.items():
        directory = artifacts / f"agent-home-{runner}"
        names = {f"soulsteads-agent-home-{version}-{platform}.tar.gz"}
        if platform.startswith("linux-"):
            names.add(deb_name)
        if platform == "linux-x86_64":
            names.update({f"soulsteads-{version}-py3-none-any.whl", f"soulsteads-{version}.tar.gz"})
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError(f"Expected a native artifact directory for {runner}")
        if {entry.name for entry in directory.iterdir()} != names:
            raise ValueError(f"Unexpected or missing assets for {runner}")
        for name in names:
            asset = directory / name
            if asset.is_symlink() or not asset.is_file() or not asset.stat().st_size:
                raise ValueError(f"Invalid artifact for {runner}: {name}")
            # Expose one Architecture: all package assembled on Linux x86-64.
            # The exact release artifact is installed again on both Linux hosts.
            if name != deb_name or platform == "linux-x86_64":
                payloads[name] = asset

    output.mkdir()
    manifest = []
    for name, source in sorted(payloads.items()):
        destination = output / name
        shutil.copyfile(source, destination)
        manifest.append(f"{checksum(destination)}  {name}\n")
    (output / "SHA256SUMS").write_text("".join(manifest), encoding="ascii")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version")
    parser.add_argument("artifacts", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        collect(args.version, args.artifacts, args.output)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
