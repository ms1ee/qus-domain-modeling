"""Analysis summary report writer."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Sequence, Tuple, Union

from config import write_text_file

PathLike = Union[str, Path]


def write_analysis_summary(path: PathLike,
                           sections: Sequence[Tuple[str, Sequence[str]]]) -> Path:
    """Write output/reports/analysis_summary.txt from (title, lines) sections."""
    lines = [
        "Analysis Summary: Markov chain infectious disease models with Brownian motion",
        "=" * 78,
        f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}",
        "",
    ]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        if body:
            lines.extend(str(item) for item in body)
        else:
            lines.append("(no results)")
        lines.append("")
    return write_text_file(path, "\n".join(lines))
