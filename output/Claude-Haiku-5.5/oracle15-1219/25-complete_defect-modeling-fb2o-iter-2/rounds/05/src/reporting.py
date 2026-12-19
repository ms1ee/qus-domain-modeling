"""Helpers for writing plain-text reports and result files."""

from __future__ import annotations

from pathlib import Path


def write_lines(path, lines) -> Path:
    """Write an iterable of text lines to ``path`` (UTF-8, creating folders)."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        handle.write("\n".join(str(line) for line in lines) + "\n")
    return target


def write_analysis_summary(path, sections) -> Path:
    """Write the brief analysis report.

    ``sections`` is a list of ``(title, lines)`` tuples in presentation order.
    """
    lines = ["Analysis Summary", "=" * 60, ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(str(item) for item in body)
        lines.append("")
    return write_lines(path, lines)
