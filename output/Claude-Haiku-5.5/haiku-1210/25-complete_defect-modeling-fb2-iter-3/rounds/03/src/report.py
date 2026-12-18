"""Text report helpers: plain text writing, epidemic metrics and the analysis summary."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Dict, List, Mapping, Sequence, Tuple, Union

import numpy as np


def write_lines(path: Union[str, Path], lines: Sequence[str]) -> Path:
    """Write lines of text to a file (UTF-8), creating parent directories."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return target


def epidemic_metrics(infectious: Sequence[float], susceptible_total: Sequence[float],
                     population: float) -> Dict[str, float]:
    """Peak infectious count, peak day and total ever-infected count of a run."""
    infected = np.asarray(infectious, dtype=float)
    peak_day = int(np.argmax(infected))
    return {
        "peak_infectious": float(infected[peak_day]),
        "peak_day": float(peak_day),
        "total_infected": float(population - np.asarray(susceptible_total, dtype=float)[-1]),
    }


def write_seir_summary(result: Mapping[str, np.ndarray], path: Union[str, Path],
                       beta: float, sigma: float, gamma: float, population: int) -> Path:
    """Summary file of the classic SEIR simulation."""
    metrics = epidemic_metrics(result["I"], result["S"], population)
    lines = [
        "SEIR model summary", "=" * 40,
        f"N = {population}, beta = {beta}, sigma = {sigma}, gamma = {gamma}",
        f"Basic reproduction number R0 = beta/gamma = {result['R0_basic']:.4f}",
        f"Days simulated = {int(result['time'][-1])}",
        f"Peak infectious = {metrics['peak_infectious']:.2f} on day {metrics['peak_day']:.0f}",
        f"Total infected over the horizon = {metrics['total_infected']:.2f}",
        f"Final recovered = {result['R'][-1]:.2f}",
        f"Final susceptible = {result['S'][-1]:.2f}",
    ]
    return write_lines(path, lines)


def write_analysis_summary(path: Union[str, Path],
                           sections: Sequence[Tuple[str, List[str]]]) -> Path:
    """Write the brief analysis report made of titled sections."""
    lines = ["Analysis summary", "=" * 60,
             f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}", ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body if body else ["(no data)"])
        lines.append("")
    return write_lines(path, lines)
