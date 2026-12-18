"""Plain-text report writers (PRD 2.6 and 5.5)."""

from __future__ import annotations

from pathlib import Path


def write_lines(path, lines) -> str:
    """Write a list of text lines to ``path`` (UTF-8) and return the path as string."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        handle.write("\n".join(str(line) for line in lines) + "\n")
    return str(target)


def write_analysis_summary(path, sections) -> str:
    """Write the brief analysis report.

    Args:
        path: output file path (output/reports/analysis_summary.txt).
        sections: mapping of section title to a list of text lines.
    """
    lines = ["Analysis summary", "=" * 60]
    for title, body in sections.items():
        lines.append("")
        lines.append(title)
        lines.append("-" * len(title))
        if body:
            lines.extend(str(item) for item in body)
        else:
            lines.append("(no results available; see the run log)")
    return write_lines(path, lines)
