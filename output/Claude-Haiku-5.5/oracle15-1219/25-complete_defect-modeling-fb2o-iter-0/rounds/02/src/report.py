"""Analysis summary report and SEIR summary text output."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Mapping, Union

import numpy as np


def write_analysis_summary(path: Union[str, Path], sections: Mapping[str, List[str]]) -> Path:
    """Write the brief analysis report: one titled section per entry in ``sections``."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Analysis summary: Markov chain / SEIR infectious disease models with Brownian motion",
        f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}",
        "",
    ]
    for title, body in sections.items():
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body if body else ["(no content)"])
        lines.append("")
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def write_seir_summary(path: Union[str, Path], result: Mapping[str, np.ndarray], r0_basic: float) -> Path:
    """Write the key statistics of the SEIR run to a text file."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    peak_day = int(np.argmax(result["I"]))
    lines = [
        "SEIR model summary",
        "==================",
        f"Days simulated: {len(result['time']) - 1}",
        f"Basic reproduction number (beta/gamma): {r0_basic:.4f}",
        f"Peak infectious: {result['I'][peak_day]:.4f} on day {peak_day}",
        f"Final susceptible: {result['S'][-1]:.4f}",
        f"Final exposed: {result['E'][-1]:.4f}",
        f"Final infectious: {result['I'][-1]:.4f}",
        f"Final recovered: {result['R'][-1]:.4f}",
        "",
    ]
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path
