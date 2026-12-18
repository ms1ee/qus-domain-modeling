"""Analysis summary report writer (PRD 2.6)."""

import os
from datetime import datetime


def write_analysis_summary(path, sections):
    """Write a plain-text analysis report.

    Args:
        path: output file path.
        sections: iterable of (title, lines) pairs.

    Returns:
        the output path.
    """
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    lines = ["Analysis Summary",
             f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}",
             "=" * 60, ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        for item in body:
            lines.append(f"  {item}")
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path
