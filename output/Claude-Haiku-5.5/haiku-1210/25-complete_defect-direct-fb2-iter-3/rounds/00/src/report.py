"""Writes the brief analysis summary report."""

from pathlib import Path


def write_analysis_summary(path, sections):
    """Write the summary report.

    ``sections`` is a list of (title, lines) tuples; each title becomes a
    heading and each line becomes a body line.
    """
    text = ["Analysis Summary", "=" * 60, ""]
    for title, lines in sections:
        text.append(title)
        text.append("-" * len(title))
        text.extend(lines if lines else ["(no data)"])
        text.append("")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(text) + "\n", encoding="utf-8")
    return path
