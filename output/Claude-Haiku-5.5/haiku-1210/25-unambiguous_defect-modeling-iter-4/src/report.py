"""Writes the brief analysis summary report."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path


def write_analysis_summary(path, sections) -> str:
    """Write a plain-text report.

    Args:
        path: output file path.
        sections: iterable of (title, lines) pairs.

    Returns:
        The written path as a string.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Analysis summary: Markov chain / SEIR epidemic models with Brownian motion",
             f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}", ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(str(item) for item in body)
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return str(path)
