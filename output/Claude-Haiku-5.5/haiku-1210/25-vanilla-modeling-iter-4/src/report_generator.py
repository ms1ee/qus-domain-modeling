"""Assembly of the analysis summary report (output/reports/analysis_summary.txt)."""

from datetime import datetime

from config import write_text_lines


def build_report_lines(sections):
    """Build report lines from an ordered list of (title, body_lines) pairs."""
    lines = [
        "ANALYSIS SUMMARY",
        "=" * 16,
        f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
        "",
    ]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body if body else ["(no data available)"])
        lines.append("")
    return lines


def write_analysis_summary(path, sections):
    """Write the analysis summary report and return its path."""
    return write_text_lines(path, build_report_lines(sections))
