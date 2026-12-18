"""Text report writers for model summaries and the final analysis."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Optional, Sequence, Tuple

import numpy as np


def write_text_report(path, lines: Sequence[str]) -> Path:
    """Write lines of text to a file, creating parent directories."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return target


def write_seir_summary(path, result: dict, parameters: Optional[Dict] = None) -> Path:
    """Write a summary of the SEIR run, including R0 and the epidemic peak."""
    I = np.asarray(result["I"])
    t = np.asarray(result["time"])
    idx = int(np.argmax(I))
    lines = [
        "SEIR model summary",
        "==================",
        f"Simulation length (days): {int(t[-1])}",
        f"Basic reproduction number R0 = {result['R0_basic']:.4f}",
        f"Peak infected = {I[idx]:.4f} on day {t[idx]:.0f}",
        f"Final S = {result['S'][-1]:.4f}",
        f"Final E = {result['E'][-1]:.4f}",
        f"Final I = {result['I'][-1]:.4f}",
        f"Final R = {result['R'][-1]:.4f}",
    ]
    if parameters:
        lines.append("")
        lines.append("Parameters:")
        for key, value in parameters.items():
            lines.append(f"  {key} = {value}")
    return write_text_report(path, lines)


def write_analysis_summary(path, sections: Sequence[Tuple[str, Sequence[str]]]) -> Path:
    """Write the analysis summary report with one titled block per section."""
    lines = ["Analysis Summary", "=" * 60, ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body)
        lines.append("")
    return write_text_report(path, lines)
