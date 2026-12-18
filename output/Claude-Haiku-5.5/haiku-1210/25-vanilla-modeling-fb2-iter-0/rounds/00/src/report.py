"""Text report helpers used by the estimation, evaluation and summary modules."""

from datetime import datetime
from pathlib import Path


def write_text_lines(path, lines):
    """Write lines of text (UTF-8) to path, creating parent folders."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return str(target)


def build_analysis_summary(sections, generated=None):
    """Build the lines of the analysis summary.

    Args:
        sections: list of (title, list_of_lines) tuples.
        generated: datetime of generation (defaults to now).
    """
    generated = generated or datetime.now()
    lines = ["ANALYSIS SUMMARY", f"Generated: {generated:%Y-%m-%d %H:%M:%S}", ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body if body else ["(no data available)"])
        lines.append("")
    return lines


def write_analysis_summary(path, sections):
    """Write the analysis summary report and return its path."""
    return write_text_lines(path, build_analysis_summary(sections))
