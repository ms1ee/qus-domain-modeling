"""Plain-text report writing utilities."""

import os


def write_lines(path, lines):
    """Write an iterable of lines to a UTF-8 text file, creating folders."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(str(line) for line in lines) + "\n")
    return path


def write_analysis_summary(path, sections):
    """Write the analysis summary report.

    ``sections`` is a list of ``(title, lines)`` tuples.
    """
    lines = ["Analysis Summary", "=" * 60, ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        if body:
            lines.extend(body)
        else:
            lines.append("(not available)")
        lines.append("")
    return write_lines(path, lines)
