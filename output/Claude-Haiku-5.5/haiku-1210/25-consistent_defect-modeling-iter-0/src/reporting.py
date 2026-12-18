"""Analysis summary report generation."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from data_management import write_lines


def write_analysis_summary(path, title: str, sections: list[tuple[str, list[str]]]) -> Path:
    """Write a plain-text analysis report made of titled sections."""
    lines = [
        title,
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "=" * len(title),
        "",
    ]
    for heading, body in sections:
        lines.append(heading)
        lines.append("-" * len(heading))
        lines.extend(body if body else ["(no data)"])
        lines.append("")
    return write_lines(lines, Path(path))
