"""Text report writers: SEIR summary and the overall analysis summary."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple, Union

import numpy as np

Section = Tuple[str, List[str]]


def write_seir_summary(path: Union[str, Path], parameters: Dict[str, Any], result: Dict[str, Any]) -> Path:
    """Write key SEIR simulation statistics to a text file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    infected = np.asarray(result["I"])
    idx = int(np.argmax(infected))
    lines = [
        "SEIR model simulation summary",
        f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
        "",
        "Parameters:",
    ]
    for key, value in parameters.items():
        lines.append(f"  {key} = {value}")
    lines += [
        "",
        f"Basic reproduction number R0 = {result['R0_basic']:.4f}",
        f"Peak infectious count = {infected[idx]:.2f} on day {int(result['time'][idx])}",
        f"Final susceptible = {np.asarray(result['S'])[-1]:.2f}",
        f"Final recovered = {np.asarray(result['R'])[-1]:.2f}",
        f"Simulated days = {int(result['time'][-1])}",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def write_analysis_summary(
    path: Union[str, Path], sections: Sequence[Section], title: str = "Analysis summary"
) -> Path:
    """Write the brief analysis report composed of titled sections."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        title,
        "=" * len(title),
        f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
        "",
    ]
    for heading, body in sections:
        lines.append(heading)
        lines.append("-" * len(heading))
        lines.extend(body if body else ["(no content)"])
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
