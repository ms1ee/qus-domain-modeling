"""Small helpers for writing text outputs."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, Union

PathLike = Union[str, Path]


def ensure_parent(path: PathLike) -> Path:
    """Create the parent directory of ``path`` if needed and return the path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def write_text(path: PathLike, lines: Iterable[str]) -> Path:
    """Write lines to a UTF-8 text file and return the path."""
    path = ensure_parent(path)
    try:
        with path.open("w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    except OSError as exc:
        raise OSError(f"Could not write {path}: {exc}") from exc
    return path
