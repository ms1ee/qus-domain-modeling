"""Analysis summary report generation."""

from __future__ import annotations

import os
from datetime import datetime
from typing import List, Sequence, Tuple


def write_analysis_summary(path, sections: Sequence[Tuple[str, List[str]]]) -> str:
    """Write the analysis report: a header followed by titled sections of text lines."""
    os.makedirs(os.path.dirname(os.path.abspath(str(path))), exist_ok=True)
    lines = [
        "Analysis Summary: Markov chain infectious disease models with Brownian motion",
        f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}",
        "=" * 78,
        "",
    ]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body if body else ["(no data)"])
        lines.append("")
    with open(str(path), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    return str(path)
