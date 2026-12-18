"""Small helpers for writing text outputs used across the project."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable


def ensure_parent(path) -> Path:
    """Create the parent directory of ``path`` if needed and return the path."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def write_lines(path, lines: Iterable[str]) -> Path:
    """Write each element of ``lines`` as one line of a UTF-8 text file."""
    target = ensure_parent(path)
    with target.open("w", encoding="utf-8") as handle:
        for line in lines:
            handle.write(f"{line}\n")
    return target
