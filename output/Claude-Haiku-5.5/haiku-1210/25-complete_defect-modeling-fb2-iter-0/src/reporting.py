"""Generation of the brief analysis report (output/reports/analysis_summary.txt)."""

import os
from datetime import datetime


def conclusion_lines(comparison_rows):
    """Return text lines naming the best model for each variable (lowest MSE)."""
    lines = []
    for variable in ("I", "R"):
        rows = [row for row in comparison_rows if row["variable"] == variable]
        if not rows:
            continue
        ranked = sorted(rows, key=lambda row: row["mse"])
        best = ranked[0]
        lines.append(f"Best model for {variable}: {best['model']} "
                     f"(MSE={best['mse']:.4g}, MAE={best['mae']:.4g})")
        for row in ranked[1:]:
            lines.append(f"  {row['model']}: MSE={row['mse']:.4g}, MAE={row['mae']:.4g}")
    return lines


def write_analysis_summary(path, sections):
    """Write the analysis report.

    Args:
        path: Output file path.
        sections: Sequence of (title, lines) pairs.

    Raises:
        OSError: If the file cannot be written.
    """
    lines = ["Analysis summary", "=" * 60,
             "Generated: " + datetime.now().isoformat(timespec="seconds"), ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body if body else ["(no data available)"])
        lines.append("")
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
