"""Generation of the analysis summary report."""

import os

from data_management import write_text


def write_analysis_summary(path, sections):
    """Write the analysis report.

    Args:
        path: output file path (output/reports/analysis_summary.txt).
        sections: list of (heading, lines) tuples in display order.
    """
    title = "Analysis Summary: Markov chain infectious disease models and Brownian motion"
    lines = [title, "=" * len(title), ""]
    for heading, body in sections:
        lines.append(heading)
        lines.append("-" * len(heading))
        lines.extend(body if body else ["(no data)"])
        lines.append("")
    write_text(os.fspath(path), lines)
    return path
