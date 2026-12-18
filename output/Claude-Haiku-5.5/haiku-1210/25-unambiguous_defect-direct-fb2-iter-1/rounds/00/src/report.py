"""Analysis report assembly and text summaries."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from config import write_text_file


def write_seir_summary(sim: dict, population: float, path: Path | str) -> Path:
    """Write output/data/seir_summary.txt for an SEIR run."""
    infected = sim["I"]
    peak_idx = int(np.argmax(infected))
    lines = [
        "SEIR simulation summary",
        f"Population N = {population:.0f}",
        f"Basic reproduction number R0 = {sim['R0_basic']:.4f}",
        f"Peak infectious = {infected[peak_idx]:.2f} on day {sim['time'][peak_idx]:.0f}",
        f"Final removed (R) = {sim['R'][-1]:.2f} ({sim['R'][-1] / population:.2%} of N)",
        f"Final susceptible (S) = {sim['S'][-1]:.2f}",
        f"Simulated days = {int(sim['time'][-1])}",
    ]
    return write_text_file(path, "\n".join(lines) + "\n")


def write_analysis_summary(path: Path | str, sections: list[tuple[str, list[str]]]) -> Path:
    """Write the brief analysis report: one heading per section."""
    lines = ["Analysis summary", "================", ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body if body else ["(no data)"])
        lines.append("")
    return write_text_file(path, "\n".join(lines) + "\n")
