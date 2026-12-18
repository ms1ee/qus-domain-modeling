"""Writing of plain-text result files and the analysis summary report."""

import os


def write_lines(path, lines):
    """Write a list of lines to a UTF-8 text file (parent directory created if needed)."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


def write_analysis_summary(path, title, sections):
    """Write the analysis report. sections is a list of (heading, list_of_lines)."""
    lines = [title, "=" * len(title), ""]
    for heading, body in sections:
        lines.append(heading)
        lines.append("-" * len(heading))
        lines.extend(body)
        lines.append("")
    return write_lines(path, lines)
