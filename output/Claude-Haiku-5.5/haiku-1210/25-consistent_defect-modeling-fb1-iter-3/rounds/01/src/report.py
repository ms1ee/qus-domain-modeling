"""Analysis summary report writer (output/reports/analysis_summary.txt)."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Dict, Sequence

from file_utils import write_lines

REPORT_SECTIONS = (
    "Data validation",
    "Model fit assessment",
    "Parameter estimation results",
    "Prediction accuracy analysis",
    "Sensitivity analysis results",
    "Model comparison conclusions",
    "Isolation and spatial analysis",
)


def build_report_lines(title: str, sections: Dict[str, Sequence[str]]) -> list:
    """Assemble the report text as a list of lines."""
    lines = [title, "=" * len(title), f"Generated on: {date.today().isoformat()}", ""]
    for name in REPORT_SECTIONS:
        lines.append(name)
        lines.append("-" * len(name))
        body = sections.get(name) or ["(no data available)"]
        lines.extend(body)
        lines.append("")
    return lines


def write_analysis_report(path, title: str, sections: Dict[str, Sequence[str]]) -> Path:
    """Write the analysis summary report and return its path."""
    return write_lines(Path(path), build_report_lines(title, sections))
