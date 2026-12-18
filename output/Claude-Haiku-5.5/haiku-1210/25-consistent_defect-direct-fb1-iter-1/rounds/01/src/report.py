"""Writes the consolidated analysis summary report."""

from pathlib import Path


def write_analysis_summary(path, sections):
    """Write a plain-text report.

    sections: list of (title, lines) tuples, written in order.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Analysis Summary: Markov chain / SEIR epidemic models and Brownian motion",
             "=" * 78, ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body if body else ["(no results available)"])
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
