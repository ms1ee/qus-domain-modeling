"""Text reports: SEIR summary and the consolidated analysis summary."""

import math
from pathlib import Path

import numpy as np

from model_evaluation import rank_parameters


def _write_lines(path, lines):
    """Write lines to a UTF-8 text file, creating directories as needed."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return target


def _fmt(value, digits=4):
    """Format a number for reports, handling None and NaN."""
    if value is None:
        return "n/a"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if not math.isfinite(number):
        return "n/a"
    return f"{number:.{digits}f}"


def write_seir_summary(result, population, path):
    """Write key SEIR outcomes (peak, final sizes, R0 and conservation check)."""
    infected = result["I"]
    peak_index = int(np.argmax(infected))
    total = result["S"] + result["E"] + result["I"] + result["R"]
    lines = [
        "SEIR model summary",
        "=" * 40,
        f"Total population N: {population}",
        f"Basic reproduction number R0 = beta*r/gamma: {_fmt(result['R0_basic'])}",
        f"Peak infectious: {_fmt(infected[peak_index], 2)} at day {int(result['time'][peak_index])}",
        f"Final susceptible: {_fmt(result['S'][-1], 2)}",
        f"Final exposed: {_fmt(result['E'][-1], 2)}",
        f"Final infectious: {_fmt(result['I'][-1], 2)}",
        f"Final recovered: {_fmt(result['R'][-1], 2)}",
        f"Final epidemic size (ever infected): {_fmt(population - result['S'][-1], 2)}",
        f"Maximum deviation of S+E+I+R from N: {_fmt(np.max(np.abs(total - population)), 6)}",
    ]
    return _write_lines(path, lines)


def _section_fit(summary):
    """Section 1: model fit assessment."""
    lines = []
    si = summary.get("si")
    sir = summary.get("sir")
    seir = summary.get("seir")
    if si:
        total = si["S"][0] + si["I"][0]
        lines.append(f"- SI model: final infected fraction {_fmt(si['I'][-1] / total, 4)}.")
    if sir:
        result = sir["result"]
        lines.append(f"- SIR model: R0 = {_fmt(sir['R0'])}, peak infectious "
                     f"{_fmt(np.max(result['I']), 1)}.")
    if seir:
        lines.append(f"- SEIR model: R0 = {_fmt(seir['R0_basic'])}, peak infectious "
                     f"{_fmt(np.max(seir['I']), 1)}.")
    data = summary.get("data")
    if data:
        lines.append(f"- Real data fit RMSE (scaled): SIR {_fmt(data['sir']['rmse'], 5)}, "
                     f"SEIR {_fmt(data['seir']['rmse'], 5)}.")
        lines.append("- Data integrity issues: " + (
            "; ".join(data["issues"]) if data["issues"] else "none"))
    if not lines:
        lines.append("- Results not available (a model step failed or was skipped).")
    return lines


def _section_estimation(summary):
    """Section 2: parameter estimation results."""
    data = summary.get("data")
    if not data:
        return ["- Real data not available; estimation skipped."]
    lines = []
    for key in ("sir", "seir"):
        fit = data[key]
        params = ", ".join(f"{name}={_fmt(value, 5)}" for name, value in fit["parameters"].items())
        lines.append(f"- {fit['model']} ({fit['method']}): {params}")
    return lines


def _section_accuracy(summary):
    """Section 3: prediction accuracy."""
    data = summary.get("data")
    if not data:
        return ["- Real data not available; accuracy analysis skipped."]
    lines = [f"- {row['model']} / {row['variable']}: MSE={_fmt(row['MSE'], 2)}, "
             f"MAE={_fmt(row['MAE'], 2)}" for row in data["rows"]]
    for var, row in data["best"].items():
        lines.append(f"- Best for {var}: {row['model']}")
    return lines


def _section_sensitivity(summary):
    """Section 4: sensitivity analysis results."""
    sens = summary.get("sensitivity")
    if not sens:
        return ["- Sensitivity analysis not available."]
    return [f"- {rank}. {name} (mean |elasticity| = {_fmt(score, 3)})"
            for rank, (name, score) in enumerate(rank_parameters(sens["rows"]), start=1)]


def _section_conclusions(summary):
    """Section 5: model comparison conclusions."""
    lines = []
    iso = summary.get("isolation")
    if iso:
        base_peak = float(np.max(iso["baseline"]["I"]))
        iso_peak = float(np.max(iso["isolated"]["I"]))
        reduction = 100.0 * (base_peak - iso_peak) / base_peak if base_peak > 0 else 0.0
        lines.append(f"- Isolation measures reduce the infectious peak by {_fmt(reduction, 1)}% "
                     f"(from {_fmt(base_peak, 1)} to {_fmt(iso_peak, 1)}).")
    spatial = summary.get("spatial")
    if spatial and spatial.get("strategies"):
        for row in spatial["strategies"]:
            lines.append(f"- Spatial strategy {row['strategy']}: total infected "
                         f"{_fmt(row['mean_total_infected'], 1)} "
                         f"({_fmt(row['reduction_total_infected_pct'], 1)}% reduction).")
    latent = summary.get("latent")
    if latent:
        labels = list(latent.keys())
        if len(labels) == 2:
            lines.append(f"- Latent-period infectiousness changes the SEIR peak from "
                         f"{_fmt(latent[labels[0]]['peak_infected'], 1)} to "
                         f"{_fmt(latent[labels[1]]['peak_infected'], 1)}.")
    if not lines:
        lines.append("- No comparison results available.")
    return lines


def build_analysis_sections(summary):
    """Build (title, lines) sections for the analysis summary from step results."""
    return [
        ("1. Model fit assessment", _section_fit(summary)),
        ("2. Parameter estimation results", _section_estimation(summary)),
        ("3. Prediction accuracy analysis", _section_accuracy(summary)),
        ("4. Sensitivity analysis results", _section_sensitivity(summary)),
        ("5. Model comparison conclusions", _section_conclusions(summary)),
    ]


def write_analysis_summary(path, sections):
    """Write the analysis summary report to ``path``."""
    lines = ["Analysis summary: Markov chain / SEIR infectious disease models", "=" * 70, ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body)
        lines.append("")
    return _write_lines(path, lines)
