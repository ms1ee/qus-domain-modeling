"""Assembly of the analysis summary report."""

from pathlib import Path

from config import REPORTS_DIR


def build_report(sections):
    """Build the report text from a list of (title, lines) pairs."""
    lines = ["Analysis Summary", "=" * 60, ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        if body:
            lines.extend(body)
        else:
            lines.append("No results available.")
        lines.append("")
    return "\n".join(lines)


def write_analysis_summary(sections, path=REPORTS_DIR / "analysis_summary.txt"):
    """Write output/reports/analysis_summary.txt and return its path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(build_report(sections), encoding="utf-8")
    return path
