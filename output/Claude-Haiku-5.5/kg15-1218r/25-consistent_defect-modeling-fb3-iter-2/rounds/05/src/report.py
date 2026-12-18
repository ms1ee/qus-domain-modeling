"""Analysis summary report writer."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import List, Sequence, Tuple


def assess_fit(normalized_rmse: float) -> str:
    """Qualitative assessment of a normalised RMSE value."""
    if normalized_rmse is None or not math.isfinite(normalized_rmse):
        return "not assessable (non-finite error)"
    if normalized_rmse < 0.05:
        return "excellent fit"
    if normalized_rmse < 0.15:
        return "good fit"
    if normalized_rmse < 0.3:
        return "fair fit"
    return "poor fit"


def write_analysis_summary(path, title: str, sections: Sequence[Tuple[str, List[str]]]) -> str:
    """Write the analysis summary report as plain text."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [title, "=" * len(title), f"generated: {datetime.now():%Y-%m-%d %H:%M:%S}", ""]
    for heading, body in sections:
        lines += [heading, "-" * len(heading)]
        lines += list(body) if body else ["(no data)"]
        lines.append("")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(out)
