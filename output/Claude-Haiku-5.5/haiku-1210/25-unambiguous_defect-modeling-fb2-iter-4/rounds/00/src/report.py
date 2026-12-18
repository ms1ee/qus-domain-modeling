"""Analysis summary report writer (output/reports/analysis_summary.txt)."""

import os
from datetime import datetime


def write_analysis_report(path, sections, title="Analysis summary"):
    """Write a plain-text report.

    Parameters
    ----------
    sections : list of (str, list of str)
        Section heading and its body lines.
    """
    lines = [title, "=" * len(title),
             f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}", ""]
    for heading, body in sections:
        lines.append(heading)
        lines.append("-" * len(heading))
        lines.extend(str(item) for item in body)
        lines.append("")
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path
