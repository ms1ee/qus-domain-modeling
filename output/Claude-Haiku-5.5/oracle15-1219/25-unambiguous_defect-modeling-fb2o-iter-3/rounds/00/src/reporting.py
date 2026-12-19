"""Writes the analysis summary report."""
from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from pathlib import Path


def write_analysis_summary(path, sections: Mapping[str, list[str]]) -> Path:
    """Write a plain-text report with one heading per section."""
    lines = [
        "Analysis summary: Markov chain epidemic models with Brownian motion",
        "=" * 70,
        f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}",
        "",
    ]
    for title, items in sections.items():
        lines.append(title)
        lines.append("-" * len(title))
        if items:
            lines.extend(f"  - {item}" for item in items)
        else:
            lines.append("  (no results)")
        lines.append("")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
