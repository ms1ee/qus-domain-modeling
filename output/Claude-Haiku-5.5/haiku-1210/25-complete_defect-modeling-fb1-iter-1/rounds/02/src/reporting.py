"""Plain-text report writing helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, Sequence, Tuple


def write_lines(path, lines: Iterable[str]) -> Path:
    """Write text lines to ``path``, creating parent directories."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def write_report(path, title: str, sections: Sequence[Tuple[str, Sequence[str]]]) -> Path:
    """Write a titled report made of (heading, body lines) sections."""
    lines = [title, "=" * len(title), ""]
    for heading, body in sections:
        lines.append(heading)
        lines.append("-" * len(heading))
        lines.extend(body)
        lines.append("")
    return write_lines(path, lines)
