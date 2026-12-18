"""Text reports: generic line writer, SEIR summary and the analysis summary."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Mapping, Sequence, Tuple

import numpy as np


def write_lines(path, lines: Sequence[str]) -> Path:
    """Write text lines to a file, creating parent directories."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def write_seir_summary(path, config: Mapping[str, Any], result: Mapping[str, Any]) -> Path:
    """Write key indicators of an SEIR simulation run."""
    infected = np.asarray(result["I"])
    idx = int(np.argmax(infected))
    final_size = float(result["R"][-1]) / float(config["N"])
    lines = [
        "SEIR model simulation summary",
        "=" * 48,
        f"Total population N: {config['N']}",
        f"Transmission rate beta: {config['beta']}",
        f"Contact rate r: {config['r']}",
        f"Incubation-to-infection rate sigma: {config['sigma']}",
        f"Recovery rate gamma: {config['gamma']}",
        f"Simulation days: {config['days']}",
        f"Basic reproduction number R0: {float(result['R0_basic']):.4f}",
        f"Peak infectious count: {infected[idx]:.2f} on day {idx}",
        f"Final epidemic size (R/N): {final_size:.4f}",
    ]
    return write_lines(path, lines)


def write_analysis_summary(path, sections: Sequence[Tuple[str, Sequence[str]]]) -> Path:
    """Write the brief analysis report built from (title, lines) sections."""
    lines = ["Analysis Summary", f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}", "=" * 60]
    for title, body in sections:
        lines.append("")
        lines.append(f"== {title} ==")
        lines.extend(body if body else ["(no data)"])
    return write_lines(path, lines)
