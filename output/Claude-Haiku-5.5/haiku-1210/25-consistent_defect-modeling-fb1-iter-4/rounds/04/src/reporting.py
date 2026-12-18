"""Analysis summary report generation."""

import logging
from datetime import date

from config import REPORTS_DIR
import os

logger = logging.getLogger(__name__)


def write_analysis_summary(path, sections):
    """Write the brief analysis report.

    Parameters
    ----------
    path : str
        Output file path (e.g. output/reports/analysis_summary.txt).
    sections : list[tuple[str, list[str]]]
        Ordered (title, lines) pairs.
    """
    os.makedirs(os.path.dirname(path) or REPORTS_DIR, exist_ok=True)
    lines = [
        "Analysis summary",
        "Markov chains in infectious disease models and Brownian motion extensions",
        f"Generated: {date.today().isoformat()}",
        "=" * 70,
    ]
    for title, body in sections:
        lines.append("")
        lines.append(title)
        lines.append("-" * len(title))
        if body:
            lines.extend(body)
        else:
            lines.append("(no data)")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("Analysis summary written to %s", path)
    return path
