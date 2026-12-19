"""Writes the brief analysis summary report."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Sequence, Tuple, Union

PathLike = Union[str, Path]


@dataclass
class AnalysisReport:
    """Location and conclusion of the written analysis report."""

    file_path: str
    conclusion: str


def write_analysis_summary(
    path: PathLike,
    sections: Sequence[Tuple[str, Sequence[str]]],
    conclusion: str,
) -> AnalysisReport:
    """Write the analysis summary with one heading per section and a final conclusion."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Analysis summary", "=" * 60, ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(str(item) for item in body)
        lines.append("")
    lines.append("Conclusion")
    lines.append("----------")
    lines.append(conclusion)
    lines.append("")
    try:
        file_path.write_text("\n".join(lines), encoding="utf-8")
    except OSError as exc:
        raise OSError(f"cannot write analysis summary {file_path}: {exc}") from exc
    return AnalysisReport(str(file_path), conclusion)
