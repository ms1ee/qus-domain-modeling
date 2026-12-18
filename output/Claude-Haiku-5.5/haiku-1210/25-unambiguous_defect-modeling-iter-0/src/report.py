"""Writes the consolidated analysis summary report."""

from datetime import datetime

from config import write_text


def write_analysis_summary(path, sections):
    """Write a plain-text report.

    Args:
        path: output file path (output/reports/analysis_summary.txt).
        sections: ordered dict mapping section title -> list of text lines.

    Returns:
        The path written.
    """
    lines = ["Analysis summary",
             f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}",
             ""]
    for title, body in sections.items():
        lines.append(title)
        lines.append("-" * len(title))
        if body:
            lines.extend(str(item) for item in body)
        else:
            lines.append("(no output)")
        lines.append("")
    return write_text(path, lines)
