"""Text report writers."""
from __future__ import annotations

from pathlib import Path
from typing import List, Sequence, Tuple, Union


def write_lines(path: Union[str, Path], lines: Sequence[str]) -> str:
    """Write text lines to a UTF-8 file, creating parent folders as needed."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(target)


def write_analysis_summary(path: Union[str, Path],
                           sections: Sequence[Tuple[str, List[str]]]) -> str:
    """Write the brief analysis report made of titled sections."""
    lines = ["Analysis summary", "=" * 60, ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body)
        lines.append("")
    return write_lines(path, lines)
