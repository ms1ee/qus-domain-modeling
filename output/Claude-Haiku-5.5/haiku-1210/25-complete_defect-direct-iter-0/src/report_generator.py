"""Plain-text report writing for analysis summaries."""

import os


def write_text_lines(path, lines):
    """Write a list of text lines to a UTF-8 file, creating directories as needed."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


def write_analysis_summary(path, sections):
    """Write the analysis report.

    ``sections`` is a list of (title, body_lines) tuples.
    """
    lines = ["Analysis Summary", "=" * 60, ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body)
        lines.append("")
    return write_text_lines(path, lines)
