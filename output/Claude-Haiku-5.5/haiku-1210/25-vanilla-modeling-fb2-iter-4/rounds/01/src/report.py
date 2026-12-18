"""Writes the brief analysis summary report."""

import os


def write_analysis_summary(path, sections, status=None):
    """Write the analysis summary.

    sections: list of (title, lines) tuples; status: optional dict {step: 'OK' | message}.
    """
    lines = ["Analysis summary", "=" * 60, ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body)
        lines.append("")
    if status:
        lines.append("Run status")
        lines.append("-" * 10)
        for step, result in status.items():
            lines.append(f"{step}: {result}")
        lines.append("")
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path
