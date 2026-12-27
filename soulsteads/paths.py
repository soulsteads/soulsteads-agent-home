"""Default Agent Home locations; never discover or move previous profiles."""

from pathlib import Path


def agents_dir() -> Path:
    """Per-user root of private, standalone Home repositories."""
    return Path.home() / ".soulsteads" / "home" / "agents"
