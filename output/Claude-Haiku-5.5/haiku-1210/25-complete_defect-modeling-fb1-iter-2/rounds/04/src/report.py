"""Generation of the brief analysis summary report."""

from __future__ import annotations

import datetime as _dt
import logging
from pathlib import Path
from typing import List, Optional, Sequence, Tuple, Union

logger = logging.getLogger(__name__)

Section = Tuple[str, List[str]]


def build_report_text(sections: Sequence[Section], generated: Optional[_dt.date] = None) -> str:
    """Assemble the report text from (title, lines) sections."""
    generated = generated or _dt.date.today()
    lines = [
        "Analysis summary",
        "Application of Markov chains in infectious disease models with Brownian motion",
        "=" * 78,
        f"Generated on: {generated.isoformat()}",
        "",
    ]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        if body:
            lines.extend(body)
        else:
            lines.append("(no results available)")
        lines.append("")
    return "\n".join(lines) + "\n"


class AnalysisReport:
    """Writes the analysis summary to disk."""

    def __init__(self, file_path: Union[str, Path], generated_date: Optional[_dt.date] = None) -> None:
        self.file_path = Path(file_path)
        self.generated_date = generated_date or _dt.date.today()

    def write(self, sections: Sequence[Section]) -> Path:
        text = build_report_text(sections, self.generated_date)
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        self.file_path.write_text(text, encoding="utf-8")
        logger.info("analysis summary written to %s", self.file_path)
        return self.file_path
