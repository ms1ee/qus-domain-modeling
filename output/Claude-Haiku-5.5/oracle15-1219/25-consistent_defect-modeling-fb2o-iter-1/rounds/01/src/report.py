"""Writes the consolidated analysis summary report."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence, Tuple

from datetime import datetime


def write_analysis_summary(
    path: Path | str,
    sections: Sequence[Tuple[str, Sequence[str]]],
) -> Path:
    """Write titled sections of text lines to ``path``.

    Parameters
    ----------
    sections : sequence of (title, lines)
        Each section is printed as a heading followed by its lines.
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Analysis summary",
        "=" * 60,
        f"generated: {datetime.now().isoformat(timespec='seconds')}",
        "",
    ]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body if body else ["(no data)"])
        lines.append("")
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target
