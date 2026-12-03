#!/usr/bin/env python3
"""Verify Debian package directory modes are stable across caller umasks."""
from __future__ import annotations

import io
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "scripts" / "build-deb.sh"


def archive_directories(package: Path, kind: str) -> list[tuple[str, int]]:
    option = "--ctrl-tarfile" if kind == "control" else "--fsys-tarfile"
    payload = subprocess.run(
        ["dpkg-deb", option, str(package)], check=True, capture_output=True
    ).stdout
    with tarfile.open(fileobj=io.BytesIO(payload), mode="r:*") as archive:
        return sorted(
            (member.name.rstrip("/") or ".", member.mode & 0o7777)
            for member in archive.getmembers()
            if member.isdir()
        )


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="soulsteads-deb-umask-") as temp:
        root = Path(temp)
        private_tmp = root / "private-tmp"
        private_tmp.mkdir(mode=0o700)
        results: dict[int, dict[str, list[tuple[str, int]]]] = {}

        for mask in (0o022, 0o077):
            output = root / f"out-{mask:03o}"
            output.mkdir(mode=0o700)
            env = os.environ.copy()
            env["TMPDIR"] = str(private_tmp)
            subprocess.run(
                [str(BUILD), "--out-dir", str(output)],
                cwd=ROOT,
                env=env,
                check=True,
                preexec_fn=lambda value=mask: os.umask(value),
            )
            packages = list(output.glob("*.deb"))
            if len(packages) != 1:
                raise SystemExit(f"umask {mask:03o}: expected one .deb, found {len(packages)}")
            results[mask] = {
                kind: archive_directories(packages[0], kind)
                for kind in ("data", "control")
            }

        if results[0o022] != results[0o077]:
            raise SystemExit(f"directory modes differ by umask: {results!r}")
        for kind, directories in results[0o022].items():
            if not directories:
                raise SystemExit(f"{kind} archive has no directory entries")
            wrong = [(name, mode) for name, mode in directories if mode != 0o755]
            if wrong:
                raise SystemExit(f"{kind} archive has non-0755 directories: {wrong!r}")
            print(f"{kind}: {len(directories)} directories, all mode 0755 under both umasks")


if __name__ == "__main__":
    main()
