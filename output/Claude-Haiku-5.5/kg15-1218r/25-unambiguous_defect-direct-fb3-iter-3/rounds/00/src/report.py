"""Writes the plain-text analysis summary report."""

import logging
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)


def write_analysis_summary(path, sections):
    """Write the report. ``sections`` is a list of (title, list_of_lines) tuples."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Analysis Summary",
        "=" * 60,
        f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}",
        "",
    ]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body if body else ["(not available)"])
        lines.append("")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    logger.info("analysis summary written to %s", path)
    return path
