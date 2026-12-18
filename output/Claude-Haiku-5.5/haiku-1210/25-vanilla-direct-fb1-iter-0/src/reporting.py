"""Writes the plain-text analysis summary report."""
from __future__ import annotations

from pathlib import Path


def write_analysis_summary(path, sections) -> Path:
    """Write a report made of titled sections.

    Args:
        path: Output file path.
        sections: Sequence of ``(title, lines)`` pairs where ``lines`` is an
            iterable of strings.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Analysis Summary", "=" * 16, ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body)
        lines.append("")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
