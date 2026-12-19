"""Text reports: SEIR run summary and the consolidated analysis summary."""

import logging
from pathlib import Path

from numerics import peak_value_and_day

logger = logging.getLogger(__name__)


def write_seir_summary(result, path):
    """Write key figures of an SEIR run to a text file.

    Args:
        result: dict returned by ``SEIRModel.run_simulation``.
        path: output file.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    peak, day = peak_value_and_day(result["I"])
    lines = [
        "SEIR MODEL SUMMARY",
        "=" * 40,
        f"Basic reproduction number R0 (beta/gamma): {result['R0_basic']:.4f}",
        f"Peak infectious count: {peak:.2f} on day {day}",
        f"Final removed count: {result['R'][-1]:.2f}",
        f"Final susceptible count: {result['S'][-1]:.2f}",
        f"Simulation length: {int(result['time'][-1])} days",
    ]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("Wrote SEIR summary to %s", path)


def write_analysis_summary(sections, path):
    """Write the consolidated analysis report.

    Args:
        sections: ordered dict of section title -> list of text lines.
        path: output file.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["ANALYSIS SUMMARY", "=" * 40, ""]
    for title, body in sections.items():
        lines.append(f"## {title}")
        lines.extend(f"  {line}" for line in body)
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("Wrote analysis summary to %s", path)
