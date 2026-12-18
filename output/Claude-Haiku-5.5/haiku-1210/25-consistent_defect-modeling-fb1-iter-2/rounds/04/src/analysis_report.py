"""Writes the brief analysis report (output/reports/analysis_summary.txt)."""

import os


def write_analysis_summary(path, sections):
    """Write a plain-text report.

    sections: list of (title, lines) tuples; lines is a list of strings.
    """
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    output = ["Analysis summary", "=" * 60, ""]
    for title, lines in sections:
        output.append(title)
        output.append("-" * len(title))
        output.extend(lines if lines else ["(no data)"])
        output.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(output))
    return path
