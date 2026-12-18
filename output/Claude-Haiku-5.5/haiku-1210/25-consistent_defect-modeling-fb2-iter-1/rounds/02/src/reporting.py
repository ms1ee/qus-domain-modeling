"""Text report writers."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path


def write_text_lines(path, lines) -> str:
    """Write a list of lines to a UTF-8 text file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(str(line) for line in lines) + "\n")
    return str(path)


def write_analysis_summary(path, sections) -> str:
    """Write the analysis report.

    `sections` is a list of (title, lines) pairs covering model fit, parameter
    estimation, prediction accuracy, sensitivity analysis and model comparison.
    """
    lines = ["Analysis Summary", "=" * 60,
             f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}", ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(str(item) for item in body)
        lines.append("")
    return write_text_lines(path, lines)
