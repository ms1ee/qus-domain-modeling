"""Builds the plain-text analysis summary report."""

from __future__ import annotations

from pathlib import Path

from settings import get_logger, write_text_file

logger = get_logger("report_generator")


def summarize_epidemic(name: str, result: dict, population: float) -> list:
    """Summary lines (peak, peak day, final size) for an SI/SIR/SEIR result."""
    import numpy as np

    infected = np.asarray(result["I"], dtype=float)
    idx = int(np.argmax(infected))
    final_size = population - float(np.asarray(result["S"])[-1])
    return [
        f"{name}: peak infected = {infected[idx]:.2f} on day {idx}",
        f"{name}: final epidemic size (N - S_end) = {final_size:.2f}",
    ]


def write_analysis_summary(path: Path, sections: list) -> None:
    """Write the analysis report.  ``sections`` is a list of (title, lines)."""
    lines = ["Analysis summary", "=" * 60]
    for title, body in sections:
        lines.append("")
        lines.append(title)
        lines.append("-" * len(title))
        if not body:
            lines.append("  (no results)")
        for item in body:
            lines.append(f"  {item}")
    write_text_file(path, lines)
    logger.info("analysis summary written to %s", path)
