"""Generation of the brief analysis report (output/reports/analysis_summary.txt)."""

import os
from datetime import datetime


def build_summary_text(sections):
    """Build the report text from a list of (heading, body) pairs."""
    lines = [
        "Analysis summary: Markov chain epidemic models and Brownian motion",
        f"Generated: {datetime.now().isoformat(timespec='seconds')}",
        "=" * 70,
        "",
    ]
    for heading, body in sections:
        lines.append(heading)
        lines.append("-" * len(heading))
        lines.append(str(body).rstrip())
        lines.append("")
    return "\n".join(lines) + "\n"


def write_analysis_summary(path, sections):
    """Write the analysis report to path and return the path."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(build_summary_text(sections))
    return path
