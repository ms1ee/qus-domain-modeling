"""Writes the brief analysis summary report (output/reports/analysis_summary.txt)."""

from __future__ import annotations

import datetime as dt
import os


def write_analysis_summary(path: str, sections: dict) -> str:
    """Write a plain-text report.

    ``sections`` maps a section title to a list of text lines.
    """
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    lines = ["Analysis summary", "=" * 60,
             f"Generated: {dt.datetime.now().isoformat(timespec='seconds')}", ""]
    for title, body in sections.items():
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body if body else ["(no results)"])
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return path
