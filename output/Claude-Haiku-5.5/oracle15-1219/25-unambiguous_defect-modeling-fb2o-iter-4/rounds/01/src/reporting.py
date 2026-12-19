"""Helpers for writing plain-text reports and fixed-width tables."""

import datetime
import logging
import os

logger = logging.getLogger(__name__)


def write_text_file(path, lines):
    """Write ``lines`` to ``path`` (UTF-8), creating parent directories."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(str(line) for line in lines) + "\n")
    logger.info("wrote %s", path)
    return path


def _format_cell(value):
    if isinstance(value, float):
        return f"{value:.6g}"
    return str(value)


def format_table(headers, rows):
    """Return fixed-width text lines for a table."""
    cells = [[_format_cell(c) for c in row] for row in rows]
    widths = [len(h) for h in headers]
    for row in cells:
        for idx, cell in enumerate(row):
            widths[idx] = max(widths[idx], len(cell))

    def render(values):
        return "  ".join(v.ljust(widths[i]) for i, v in enumerate(values))

    lines = [render(headers), render(["-" * w for w in widths])]
    lines.extend(render(row) for row in cells)
    return lines


def write_analysis_summary(path, sections):
    """Write the consolidated analysis report.

    ``sections`` is a list of ``(title, body_lines)`` tuples.
    """
    lines = [
        "Analysis summary",
        f"generated: {datetime.datetime.now():%Y-%m-%d %H:%M:%S}",
        "",
    ]
    for title, body in sections:
        lines.append(f"== {title} ==")
        lines.extend(str(item) for item in body)
        lines.append("")
    return write_text_file(path, lines)
