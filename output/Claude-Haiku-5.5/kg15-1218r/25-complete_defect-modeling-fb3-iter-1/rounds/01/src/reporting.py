"""Helpers for writing plain-text result files and reports."""

import os


def write_lines(path, lines):
    """Write a list of lines to a UTF-8 text file, creating folders if needed."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(str(line) for line in lines) + "\n")
    return path


def build_report_lines(title, sections):
    """Assemble a titled report from a list of (heading, body_lines) pairs."""
    lines = [title, "=" * len(title), ""]
    for heading, body in sections:
        lines.append(heading)
        lines.append("-" * len(heading))
        lines.extend(body)
        lines.append("")
    return lines
