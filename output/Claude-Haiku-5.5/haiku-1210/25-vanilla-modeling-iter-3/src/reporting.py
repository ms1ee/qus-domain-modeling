"""Text reports: SEIR run summary and the consolidated analysis summary."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Iterable, List, Mapping, Sequence, Tuple

import numpy as np


def write_seir_summary(path, result: Mapping, model_config: Mapping) -> Path:
    """Write the SEIR run summary (peak, final sizes, reproduction number)."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    infectious = np.asarray(result["I"])
    peak_index = int(np.argmax(infectious))
    lines = [
        "SEIR model run summary",
        "=" * 40,
        f"Population N: {model_config.get('N')}",
        f"beta={model_config.get('beta')}, sigma={model_config.get('sigma')}, "
        f"gamma={model_config.get('gamma')}, r={model_config.get('r')}",
        f"Simulated days: {len(infectious) - 1}",
        f"Basic reproduction number R0 = beta*r/gamma: {result['R0_basic']:.4f}",
        f"Peak infectious: {infectious[peak_index]:.2f} on day {peak_index}",
        f"Final susceptible: {result['S'][-1]:.2f}",
        f"Final recovered: {result['R'][-1]:.2f}",
    ]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def write_analysis_summary(path, sections: Sequence[Tuple[str, Sequence[str]]]) -> Path:
    """Write the consolidated analysis report made of titled sections."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines: List[str] = [
        "ANALYSIS SUMMARY: Markov chain infectious disease models with Brownian motion",
        "=" * 78,
        f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}",
        "",
    ]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        body_lines = list(body)
        if body_lines:
            lines.extend(f"  {entry}" for entry in body_lines)
        else:
            lines.append("  (no data)")
        lines.append("")
    out.write_text("\n".join(lines), encoding="utf-8")
    return out
