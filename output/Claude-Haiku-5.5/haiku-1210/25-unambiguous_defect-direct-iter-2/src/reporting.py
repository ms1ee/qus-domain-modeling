"""Assembly of the human-readable analysis summary."""

import logging

from io_utils import write_text

logger = logging.getLogger(__name__)


def write_analysis_summary(path, sections):
    """Write the analysis report.

    ``sections`` is a sequence of ``(title, lines)`` pairs; each section is
    rendered with an underlined heading.
    """
    lines = ["Analysis summary", "=" * 60, ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body)
        lines.append("")
    logger.info("Writing analysis summary to %s", path)
    return write_text(path, lines)
