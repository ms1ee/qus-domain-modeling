"""Plain-text report writers for results, summaries and comparisons."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)


def write_lines(path, lines) -> Path:
    """Write a list of text lines to ``path`` (parent directories are created)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(str(line) for line in lines) + "\n")
    logger.info("Wrote %s", path)
    return path


def write_seir_summary(path, result: dict, model) -> Path:
    """Summary and daily table of the SEIR run (output/data/seir_summary.txt)."""
    infected = np.asarray(result["I"])
    peak_day = int(np.argmax(infected))
    lines = [
        "SEIR model summary",
        "==================",
        f"Population N: {model.N:.0f}",
        f"Simulation days: {model.days}",
        f"Time step (days): {model.dt}",
        f"Basic reproduction number R0: {result['R0_basic']:.4f}",
        f"Peak infectious: {infected[peak_day]:.2f} on day {peak_day}",
        f"Final epidemic size: {model.N - result['S'][-1]:.2f}",
        f"Final recovered: {result['R'][-1]:.2f}",
        "",
        f"{'day':>5} {'S':>14} {'E':>14} {'I':>14} {'R':>14}",
    ]
    for day in range(len(infected)):
        lines.append(
            f"{day:>5} {result['S'][day]:>14.4f} {result['E'][day]:>14.4f} "
            f"{result['I'][day]:>14.4f} {result['R'][day]:>14.4f}"
        )
    return write_lines(path, lines)


def write_model_comparison(path, rows: list[dict], notes: list[str]) -> Path:
    """Table of MSE / MAE per model followed by free-text notes."""
    lines = [
        "Model prediction comparison (observed infectious cases vs. model predictions)",
        "=" * 78,
        f"{'Model':<24}{'MSE':>18}{'MAE':>18}",
    ]
    for row in rows:
        lines.append(f"{row['model_name']:<24}{row['mse']:>18.4f}{row['mae']:>18.4f}")
    lines += ["", "Notes:"] + [f"  - {note}" for note in notes]
    return write_lines(path, lines)


def write_latent_comparison(path, rows: list[dict]) -> Path:
    """Comparison of SEIR runs with and without infectiousness in the incubation period."""
    lines = [
        "Latent period comparison (SEIR model)",
        "=" * 37,
        f"{'Latent infectious':<20}{'Peak infected':>16}{'Peak day':>10}{'Final size':>16}",
    ]
    for row in rows:
        label = "yes" if row["with_latent_infectiousness"] else "no"
        lines.append(
            f"{label:<20}{row['peak_infected']:>16.2f}{row['peak_day']:>10d}{row['final_size']:>16.2f}"
        )
    if len(rows) == 2:
        without, with_latent = rows[0], rows[1]
        lines += [
            "",
            f"Peak increase when exposed individuals are infectious: "
            f"{with_latent['peak_infected'] - without['peak_infected']:+.2f}",
            f"Final size increase: {with_latent['final_size'] - without['final_size']:+.2f}",
        ]
    return write_lines(path, lines)


def write_analysis_summary(path, title: str, sections: list[tuple[str, list[str]]]) -> Path:
    """Write the overall analysis report built from (heading, lines) sections."""
    lines = [
        title,
        "=" * len(title),
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
    ]
    for heading, body in sections:
        lines += [heading, "-" * len(heading)]
        lines += [f"  {item}" for item in body] if body else ["  (no data)"]
        lines.append("")
    return write_lines(path, lines)
