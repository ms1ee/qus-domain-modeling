"""Text reports: aligned tables, the SEIR summary and the analysis summary."""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)


def write_text(path, lines):
    """Write lines to a UTF-8 text file (creating parent directories)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("wrote %s", path)
    return path


def _fmt(value):
    if isinstance(value, (float, np.floating)):
        if np.isnan(value):
            return "nan"
        return f"{float(value):.6g}"
    return str(value)


def format_table(rows, columns):
    """Return aligned text lines for a list of row dicts."""
    cells = [[_fmt(row.get(col, "")) for col in columns] for row in rows]
    widths = [max([len(col)] + [len(row[i]) for row in cells])
              for i, col in enumerate(columns)]
    header = "  ".join(col.ljust(w) for col, w in zip(columns, widths))
    separator = "  ".join("-" * w for w in widths)
    body = ["  ".join(v.ljust(w) for v, w in zip(row, widths))
            for row in cells]
    return [header, separator] + body


def write_seir_summary(path, result, population):
    """Write a short summary of an SEIR run."""
    infectious = np.asarray(result["I"], dtype=float)
    peak_day = int(np.argmax(infectious))
    lines = [
        "SEIR model summary",
        "==================",
        f"Population N: {population}",
        f"Simulation length: {len(infectious) - 1} days",
        "Basic reproduction number R0 = beta*r*(1/gamma + eps/sigma): "
        f"{result['R0_basic']:.4f}",
        f"Peak infectious: {infectious[peak_day]:.2f} on day {peak_day}",
        f"Final susceptible: {result['S'][-1]:.2f}",
        f"Final recovered (epidemic size): {result['R'][-1]:.2f}",
        f"Total infections (N - S_end): {population - result['S'][-1]:.2f}",
    ]
    return write_text(path, lines)


def write_analysis_summary(path, sections):
    """Write the consolidated analysis report.

    ``sections`` is a list of (title, lines) pairs.
    """
    lines = ["Analysis summary", "================", ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(f"  {line}" if line else "" for line in body)
        lines.append("")
    return write_text(path, lines)
