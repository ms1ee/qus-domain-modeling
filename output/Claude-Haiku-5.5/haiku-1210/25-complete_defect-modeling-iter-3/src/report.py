"""Text report writers."""

from datetime import datetime
from pathlib import Path


def write_lines(path, lines):
    """Write a list of lines to a UTF-8 text file and return its path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def write_analysis_summary(path, sections):
    """Write the brief analysis report.

    ``sections`` maps a section title to a list of text lines.
    """
    lines = [
        "Analysis summary: Markov chain / SEIR infectious disease models with Brownian motion",
        f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}",
        "",
    ]
    for title, body in sections.items():
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body if body else ["(no data available)"])
        lines.append("")
    return write_lines(path, lines)
