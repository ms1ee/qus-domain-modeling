"""Writers for result files (text, CSV, JSON) and the analysis summary report."""
from __future__ import annotations

import csv
import json
import logging
import math
from datetime import datetime
from pathlib import Path
from typing import Iterable, List, Sequence, Tuple

import numpy as np

logger = logging.getLogger(__name__)


def _json_default(obj):
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, Path):
        return str(obj)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serialisable")


def write_json(path, data: dict) -> Path:
    """Write a configuration or metadata dictionary as JSON."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, default=_json_default)
    logger.info("Wrote JSON %s", target)
    return target


def _write_lines(path, lines: Iterable[str]) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("Wrote %s", target)
    return target


def write_csv(path, rows: Sequence[dict], fieldnames: Sequence[str]) -> Path:
    """Write a list of dictionaries as CSV."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fieldnames))
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    logger.info("Wrote CSV %s", target)
    return target


def write_parameter_estimation(path, fits: dict, population: float, source: str) -> Path:
    """Fitted parameters, standard errors, relative errors and fit quality."""
    lines = ["Parameter estimation results", "=" * 40,
             f"Data source: {source}", f"Total population N: {population:g}", ""]
    for name, fit in fits.items():
        lines.append(f"Model: {name}")
        lines.append(f"  Fit successful: {fit.success} ({fit.message})")
        if not fit.estimates:
            lines.append("  No parameters estimated.")
            lines.append("")
            continue
        for est in fit.estimates:
            rel = est.relativeError * 100 if math.isfinite(est.relativeError) else float("nan")
            lines.append(f"  {est.parameterName} = {est.fittedValue:.6f} "
                         f"+/- {est.error:.6f} (std. error, relative {rel:.2f}%)")
        lines.append(f"  RMSE of fit = {fit.rmse:.4f}")
        if name in ("SIR", "SEIR"):
            beta, gamma = fit.value("beta"), fit.value("gamma")
            r0 = beta / gamma if gamma and gamma > 0 else float("inf")
            lines.append(f"  Estimated basic reproduction number beta/gamma = {r0:.4f}")
        lines.append("")
    return _write_lines(path, lines)


def write_model_comparison(path, rows: List[dict], best: str, source: str) -> Path:
    """MSE and MAE of each model's predictions."""
    lines = ["Model prediction error comparison", "=" * 40,
             f"Observed data: {source}",
             "Metrics: MSE and MAE on infected (I) and recovered (R) series", ""]
    header = f"{'model':<8}{'I_MSE':>16}{'I_MAE':>14}{'R_MSE':>16}{'R_MAE':>14}"
    lines.append(header)
    for row in rows:
        lines.append(f"{row['model']:<8}{row['I_mse']:>16.4f}{row['I_mae']:>14.4f}"
                     f"{row['R_mse']:>16.4f}{row['R_mae']:>14.4f}")
    lines.append("")
    lines.append(f"Conclusion: lowest infected-series MSE is achieved by {best}.")
    return _write_lines(path, lines)


def write_latent_comparison(path, rows: List[dict]) -> Path:
    """Comparison of SEIR runs with and without latent-period infectiousness."""
    lines = ["Latent-period infectiousness comparison", "=" * 40, ""]
    for row in rows:
        lines.append(f"Scenario: {row['scenario']} (latent_infectivity={row['latent_infectivity']})")
        lines.append(f"  basic R0 (beta*r/gamma) = {row['basic_R0']:.4f}")
        lines.append(f"  peak infected = {row['peak_infected']:.1f} on day {row['peak_day']:.0f}")
        lines.append(f"  total infected = {row['total_infected']:.1f}")
        lines.append(f"  final recovered = {row['final_recovered']:.1f}")
        lines.append("")
    if len(rows) >= 2:
        diff = rows[1]["total_infected"] - rows[0]["total_infected"]
        lines.append(f"Difference in total infections (with - without): {diff:.1f}")
        lines.append("Infectiousness during the incubation period increases the final epidemic size.")
    return _write_lines(path, lines)


def write_sensitivity_csv(path, rows: List[dict]) -> Path:
    """Sensitivity analysis data."""
    fieldnames = ["parameter", "variation_rate", "parameter_value", "peak_infected",
                  "peak_day", "total_infected", "final_recovered",
                  "relative_change_peak", "relative_change_total"]
    return write_csv(path, rows, fieldnames)


def write_sensitivity_summary(path, base_metrics: dict, summary: dict, rows: List[dict]) -> Path:
    """Textual summary of the sensitivity analysis."""
    lines = ["Sensitivity analysis summary (SEIR model)", "=" * 40,
             f"Baseline peak infected = {base_metrics['peak_infected']:.1f}",
             f"Baseline total infected = {base_metrics['total_infected']:.1f}", "",
             "Mean absolute relative change of total infections per parameter:"]
    for name, value in sorted(summary.items(), key=lambda item: -item[1]):
        lines.append(f"  {name}: {100 * value:.2f}%")
    if summary:
        most = max(summary, key=summary.get)
        lines.append("")
        lines.append(f"Most sensitive parameter: {most}")
    lines.append(f"Number of perturbations evaluated: {len(rows)}")
    return _write_lines(path, lines)


def write_seir_summary(path, result: dict, model) -> Path:
    """Summary of the basic SEIR simulation."""
    infected = np.asarray(result["I"], dtype=float)
    peak = int(np.argmax(infected))
    lines = ["SEIR simulation summary", "=" * 40,
             f"Population N = {model.N}",
             f"beta = {model.beta}, sigma = {model.sigma}, gamma = {model.gamma}, r = {model.r}",
             f"Basic reproduction number R0 = {result['R0_basic']:.4f}",
             f"Peak infectious = {infected[peak]:.1f} on day {int(result['time'][peak])}",
             f"Final susceptible = {result['S'][-1]:.1f}",
             f"Final recovered = {result['R'][-1]:.1f}",
             f"Simulation days = {int(result['time'][-1])}"]
    return _write_lines(path, lines)


def write_analysis_summary(path, sections: List[Tuple[str, List[str]]]) -> Path:
    """Assemble the analysis report from (title, lines) sections."""
    lines = ["Analysis summary", "=" * 40,
             f"Generated: {datetime.now().isoformat(timespec='seconds')}", ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body)
        lines.append("")
    return _write_lines(path, lines)
