"""Writes the brief analysis summary report."""

import os
from datetime import datetime


def write_analysis_summary(path, sections):
    """Write a plain-text report.

    Args:
        path: output file path.
        sections: list of (title, lines) tuples; lines is a list of strings.

    Returns:
        str: the path written.
    """
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lines = [
        "Analysis Summary",
        "=" * 60,
        f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
        "",
    ]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        if body:
            lines.extend(f"  {line}" for line in body)
        else:
            lines.append("  (no data available)")
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return path
