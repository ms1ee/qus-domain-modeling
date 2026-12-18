"""Helpers for writing text reports and result files."""

import os


def write_text(path, lines):
    """Write a list of lines (or a single string) to ``path`` as UTF-8 text."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    if isinstance(lines, str):
        text = lines
    else:
        text = "\n".join(str(line) for line in lines) + "\n"
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


def build_analysis_summary(sections):
    """Assemble the analysis summary from ``(title, body)`` pairs."""
    lines = ["Analysis Summary", "=" * 60, ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.append(body.rstrip() if body else "(no data)")
        lines.append("")
    return "\n".join(lines) + "\n"
