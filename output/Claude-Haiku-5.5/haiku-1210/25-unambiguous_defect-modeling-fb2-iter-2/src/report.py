"""Assembles the analysis summary report."""

import datetime
import os


def build_report(sections, title="Analysis summary"):
    """Build the report text.

    Args:
        sections: list of (heading, lines) tuples.
        title: report title.

    Returns:
        str: the complete report.
    """
    lines = [title, "=" * len(title),
             f"Generated: {datetime.datetime.now():%Y-%m-%d %H:%M:%S}", ""]
    for heading, body in sections:
        lines.append(heading)
        lines.append("-" * len(heading))
        lines.extend(body if body else ["(no results)"])
        lines.append("")
    return "\n".join(lines) + "\n"


def write_analysis_summary(path, sections):
    """Write the analysis summary to ``path`` and return the path."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    text = build_report(sections)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path
