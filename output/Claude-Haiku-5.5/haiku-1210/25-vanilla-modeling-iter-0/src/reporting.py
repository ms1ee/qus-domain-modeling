"""Small helpers for writing text outputs and the analysis summary."""

from __future__ import annotations

import os
from typing import Iterable, List, Sequence, Tuple


def ensure_parent_dir(path: str) -> None:
    """Create the parent directory of ``path`` if it does not exist."""
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)


def write_lines(path: str, lines: Iterable[str]) -> str:
    """Write text lines to ``path`` (UTF-8) and return the path."""
    ensure_parent_dir(path)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


def write_analysis_summary(path: str,
                           sections: Sequence[Tuple[str, Sequence[str]]]) -> str:
    """Write the brief analysis report.

    Args:
        path: Output file path.
        sections: Sequence of (title, lines) pairs.

    Returns:
        The output path.
    """
    lines: List[str] = ["ANALYSIS SUMMARY", "=" * 60, ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body)
        lines.append("")
    return write_lines(path, lines)
