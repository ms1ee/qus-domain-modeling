"""Writes the brief analysis report (output/reports/analysis_summary.txt)."""

import os


def write_analysis_summary(path, sections):
    """Write the report.

    ``sections`` is a list of (title, lines) tuples; each line is a string.
    Returns the list of text lines that were written.
    """
    lines = ["Analysis summary", "=" * 16, ""]
    for index, (title, body) in enumerate(sections, start=1):
        lines.append(f"{index}. {title}")
        lines.append("-" * (len(title) + 3))
        for line in body:
            lines.append(f"  {line}" if line else "")
        lines.append("")
    directory = os.path.dirname(str(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return lines
