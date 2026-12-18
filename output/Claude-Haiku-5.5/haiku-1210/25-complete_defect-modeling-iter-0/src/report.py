"""Text and report writers for the program outputs."""

import datetime
import os
from typing import Dict, List, Mapping


def ensure_parent_dir(path):
    """Create the parent directory of a file path if it does not exist."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)


def write_lines(path, lines):
    """Write a list of text lines to a UTF-8 file."""
    ensure_parent_dir(path)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


def write_analysis_summary(path, sections: Mapping[str, List[str]]):
    """Write the brief analysis report with one titled block per section."""
    lines = [
        "Analysis summary",
        "Generated: " + datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "",
    ]
    for title, body in sections.items():
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body if body else ["(no results)"])
        lines.append("")
    return write_lines(path, lines)


def write_seir_summary(path, summary: Dict[str, float], basic_reproduction_number: float):
    """Write the summary of the classic SEIR simulation."""
    lines = [
        "SEIR model summary (PRD parameters)",
        f"basic_reproduction_number = {basic_reproduction_number:.6f}",
    ]
    for key, value in summary.items():
        lines.append(f"{key} = {value}")
    return write_lines(path, lines)
