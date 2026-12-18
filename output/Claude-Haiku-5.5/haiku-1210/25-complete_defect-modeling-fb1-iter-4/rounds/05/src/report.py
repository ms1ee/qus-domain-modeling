"""Writes the brief analysis summary report."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Sequence, Tuple, Union


def write_analysis_summary(
    path: Union[str, Path],
    sections: Sequence[Tuple[str, Sequence[str]]],
) -> Path:
    """Write the analysis report as numbered sections.

    Args:
        path: target file (for example output/reports/analysis_summary.txt).
        sections: pairs of (section title, list of text lines).

    Raises:
        OSError: if the report cannot be written.
    """
    lines = [
        "Analysis Summary",
        "Markov chain infectious disease models and Brownian motion optimisation",
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
    ]
    for index, (title, body) in enumerate(sections, start=1):
        lines.append(f"{index}. {title}")
        lines.append("-" * (len(title) + 3))
        if body:
            lines.extend(str(item) for item in body)
        else:
            lines.append("(no data)")
        lines.append("")
    target = Path(path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError as exc:
        raise OSError(f"cannot write report {target}: {exc}") from exc
    return target
