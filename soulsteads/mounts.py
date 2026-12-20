"""Resolve filesystem paths behind Linux bind mounts without walking their trees."""

import os
import re
import stat
from pathlib import Path

from .core import HomeError


def paths_overlap(first, second):
    return first.is_relative_to(second) or second.is_relative_to(first)


def mount_id(fd):
    with open(f"/proc/self/fdinfo/{fd}", encoding="ascii") as info:
        for line in info:
            if line.startswith("mnt_id:"):
                return line.split()[1]
    raise HomeError("cannot verify the selected filesystem mount")


def mounts():
    def decode(raw):
        decoded = re.sub(rb"\\([0-7]{3})", lambda match: bytes([int(match[1], 8)]), raw)
        return Path(os.fsdecode(decoded))

    with open("/proc/self/mountinfo", "rb") as info:
        return {
            fields[0].decode("ascii"): (fields[2], decode(fields[3]), decode(fields[4]))
            for line in info
            if (fields := line.split())
        }


def mounted_fd(fd, location, inventory):
    """Return the mount, device and filesystem-relative location of an open path."""
    mount = mount_id(fd)
    try:
        device, root, target = inventory[mount]
        return mount, device, root / location.relative_to(target)
    except (KeyError, ValueError):
        raise HomeError("cannot verify the selected filesystem path") from None


def mounted_path(path, inventory, *, allow_missing=False):
    location = path
    while True:
        try:
            fd = os.open(location, os.O_PATH | os.O_NOFOLLOW)
            break
        except FileNotFoundError:
            if not allow_missing or location == location.parent:
                raise
            location = location.parent
    try:
        if stat.S_ISLNK(os.fstat(fd).st_mode):
            raise HomeError("cannot verify a symlinked filesystem path")
        mount, device, physical = mounted_fd(fd, location, inventory)
        return mount, device, physical / path.relative_to(location)
    finally:
        os.close(fd)
