"""Writing of the consolidated analysis summary report."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from datetime import datetime


def write_analysis_summary(
    path: Path | str,
    sections: Sequence[tuple[str, Sequence[str]]],
) -> Path:
    """Write the analysis summary with one headed section per stage."""
    lines = [
        "Analysis summary",
        "Markov chain epidemic models and Brownian motion spatial optimisation",
        f"Generated: {datetime.now().isoformat(timespec='seconds')}",
        "=" * 70,
        "",
    ]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(str(item) for item in body)
        lines.append("")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        target.write_text("\n".join(lines), encoding="utf-8")
    except OSError as exc:
        raise ValueError(f"cannot write analysis summary {target}: {exc}") from exc
    return target
