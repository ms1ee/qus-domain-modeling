"""Writes the consolidated analysis summary report."""

import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def write_analysis_summary(path, sections, title="Analysis summary"):
    """Write a plain-text report.

    Args:
        path: destination file (output/reports/analysis_summary.txt).
        sections: list of (heading, list_of_lines) tuples.
        title: report title.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [title, "=" * len(title), ""]
    for heading, body in sections:
        lines.append(heading)
        lines.append("-" * len(heading))
        lines.extend(str(item) for item in body)
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    logger.info("analysis summary written to %s", path)
    return path
