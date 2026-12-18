"""Writes the brief analysis report."""

from config import ensure_parent_dir

REPORT_TITLE = "ANALYSIS SUMMARY"
REPORT_SUBTITLE = "Markov chain infectious disease models with Brownian motion optimization"


def write_analysis_summary(path, sections):
    """Write the analysis report.

    Parameters
    ----------
    path : str
        Output file path (output/reports/analysis_summary.txt).
    sections : dict
        Ordered mapping ``section title -> list of text lines``.
    """
    ensure_parent_dir(path)
    lines = [REPORT_TITLE, REPORT_SUBTITLE, "=" * 72, ""]
    for title, body in sections.items():
        lines.append(title)
        lines.append("-" * len(title))
        if body:
            lines.extend(body)
        else:
            lines.append("No results available.")
        lines.append("")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return path
