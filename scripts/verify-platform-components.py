#!/usr/bin/env python3
"""Consumer acceptance: verify the pinned two-file Platform bundle and package payloads.

The canonical Platform exporter verifies the complete reviewed source bundle.
This product check is intentionally limited to the expected component names,
independent manifest pin, and exact source/build artifact bytes; never downloads
or executes a component to verify it.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import tarfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE_PACKAGE = "soulsteads"
WHEEL_PACKAGE = "soulsteads"
COMPONENTS = {
    "python-json-pairs": "platform_json_pairs.py",
    "python-debian-version": "platform_debian_version.py",
}
MAX_BYTES = 1024 * 1024


def check(condition):
    if not condition:
        raise ValueError("Platform component verification refused")


def source_bytes(path):
    # Consumer source roots are trusted checkout paths; refuse linked or
    # nonregular files and observe an unchanged bounded file while reading.
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        before = os.fstat(stream.fileno())
        check(stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and 0 < before.st_size <= MAX_BYTES)
        data = stream.read(MAX_BYTES + 1)
        after = os.fstat(stream.fileno())
    identity = lambda info: (info.st_dev, info.st_ino, info.st_mode, info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
    check(len(data) == before.st_size and identity(before) == identity(after) == identity(path.lstat()))
    return data


def verify_source(root=ROOT):
    pin_bytes = source_bytes(root / "platform-components.pin.json")
    pin = json.loads(pin_bytes)
    check(set(pin) == {"schema_version", "repository", "source_commit", "manifest_sha256", "exporter_commit"}
          and type(pin["schema_version"]) is int and pin["schema_version"] == 1
          and pin["repository"] == "https://github.com/soulsteads/soulsteads-platform"
          and re.fullmatch("[0-9a-f]{40}", pin["source_commit"]) is not None
          and re.fullmatch("[0-9a-f]{40}", pin["exporter_commit"]) is not None
          and re.fullmatch("[0-9a-f]{64}", pin["manifest_sha256"]) is not None)
    directory = root / SOURCE_PACKAGE / "_platform"
    check(directory.is_dir() and not directory.is_symlink())
    expected = {"components.json", *COMPONENTS.values()}
    # Ignore interpreter caches, not other generated source or hidden files.
    # The canonical export itself never contains or permits extra entries.
    check({entry.name for entry in directory.iterdir() if entry.name != "__pycache__"} == expected)
    manifest_bytes = source_bytes(directory / "components.json")
    check(hashlib.sha256(manifest_bytes).hexdigest() == pin["manifest_sha256"])
    manifest = json.loads(manifest_bytes)
    check(manifest["schema_version"] == 1 and manifest["source_commit"] == pin["source_commit"]
          and manifest["repository"] == pin["repository"] and set(manifest["components"]) == set(COMPONENTS))
    payloads = {"components.json": manifest_bytes}
    for component, name in COMPONENTS.items():
        metadata = manifest["components"][component]
        check(metadata["file"] == name and metadata["source"] == f"tooling/{name}")
        payload = source_bytes(directory / name)
        check(len(payload) == metadata["bytes"] and hashlib.sha256(payload).hexdigest() == metadata["sha256"])
        payloads[name] = payload
    return payloads, pin_bytes


def verify_wheel(path, payloads):
    with zipfile.ZipFile(path) as archive:
        check(not any(PurePosixPath(info.filename).parts[:1] in {("platform",), (".gitmodules",), (".git",)}
                      for info in archive.infolist()))
        prefix = f"{WHEEL_PACKAGE}/_platform/"
        members = [info for info in archive.infolist() if info.filename.startswith(prefix) and not info.is_dir()]
        check(len(members) == len(payloads) and {info.filename for info in members} == {prefix + name for name in payloads})
        for info in members:
            expected = payloads[info.filename[len(prefix):]]
            check(stat.S_IFMT(info.external_attr >> 16) in (0, stat.S_IFREG) and info.file_size == len(expected))
            check(archive.read(info) == expected)


def verify_sdist(path, payloads, pin_bytes):
    with tarfile.open(path, "r:gz") as archive:
        expected = {f"{SOURCE_PACKAGE}/_platform/{name}": data for name, data in payloads.items()}
        expected["platform-components.pin.json"] = pin_bytes
        found = {}
        for info in archive:
            parts = PurePosixPath(info.name).parts
            check(parts[1:2] not in {("platform",), (".gitmodules",), (".git",)})
            suffix = "/".join(parts[1:])
            if suffix not in expected:
                check(not suffix.startswith(f"{SOURCE_PACKAGE}/_platform/"))
                continue
            check(parts and parts[0] not in ("", ".", "..", "/") and suffix not in found and info.isfile() and info.size == len(expected[suffix]))
            stream = archive.extractfile(info)
            check(stream is not None and stream.read(len(expected[suffix]) + 1) == expected[suffix])
            found[suffix] = parts[0]
        check(set(found) == set(expected) and len(set(found.values())) == 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path)
    parser.add_argument("--sdist", type=Path)
    args = parser.parse_args()
    try:
        payloads, pin = verify_source()
        if args.wheel is not None:
            verify_wheel(args.wheel, payloads)
        if args.sdist is not None:
            verify_sdist(args.sdist, payloads, pin)
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile, tarfile.TarError):
        raise SystemExit("Platform component verification refused.") from None
    print("Verified pinned Platform component source and requested artifacts.")


if __name__ == "__main__":
    main()
