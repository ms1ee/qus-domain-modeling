"""Model evaluation: sensitivity analysis, prediction error comparison,
latent-period infectiousness study and the analysis summary report."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Sequence, Tuple

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from parameter_estimation import EstimationResult

LOGGER = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "r", "sigma", "gamma")


@dataclass
class PredictionError:
    """Mean squared and mean absolute error of one model against observations."""

    model_name: str
    mse: float
    mae: float


@dataclass
class LatentPeriodComparison:
    """Peak and final-size comparison with and without latent-period infectiousness."""

    peak_infected_with: float
    peak_infected_without: float
    peak_day_with: float
    peak_day_without: float
    final_size_with: float
    final_size_without: float
    output_path: str


def write_lines(path: str, lines: Sequence[object]) -> str:
    """Write ``lines`` to a UTF-8 text file, creating directories as needed."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(str(line) for line in lines) + "\n")
    return path


def _safe_ratio(numerator: float, denominator: float) -> float:
    if denominator == 0 or not np.isfinite(denominator):
        return float("nan")
    return numerator / denominator


def _seir_row(label: str, pct: float, value: float, config: Dict) -> Dict:
    result = SEIRModel(config).run_simulation()
    infectious = result["I"]
    peak_index = int(np.argmax(infectious))
    return {
        "parameter": label,
        "perturbation_percent": round(pct * 100.0, 6),
        "parameter_value": value,
        "peak_infected": float(infectious.max()),
        "peak_day": float(result["time"][peak_index]),
        "final_size": float(result["R"][-1]),
        "basic_reproduction_number": float(result["R0_basic"]),
    }


def run_sensitivity_analysis(base_config: Dict, output_csv: str,
                             perturbations: Sequence[float] = (-0.2, -0.1, 0.1, 0.2),
                             parameters: Sequence[str] = SENSITIVITY_PARAMETERS) -> pd.DataFrame:
    """Perturb each parameter of the SEIR model and record peak and final size.

    Writes ``output_csv`` and returns the results table. Invalid perturbed
    configurations are logged and skipped.
    """
    rows = [_seir_row("baseline", 0.0, float("nan"), dict(base_config))]
    for name in parameters:
        if name not in base_config:
            raise KeyError(f"sensitivity parameter '{name}' is missing from the base configuration")
        base_value = float(base_config[name])
        for pct in perturbations:
            cfg = dict(base_config)
            cfg[name] = base_value * (1.0 + pct)
            try:
                rows.append(_seir_row(name, pct, cfg[name], cfg))
            except ValueError as exc:
                LOGGER.warning("skipping perturbed run %s %+.0f%%: %s", name, pct * 100, exc)
    table = pd.DataFrame(rows)
    os.makedirs(os.path.dirname(os.path.abspath(output_csv)), exist_ok=True)
    table.to_csv(output_csv, index=False)
    return table


def summarize_sensitivity(table: pd.DataFrame, path: str) -> List[str]:
    """Compute +/-10% elasticities of peak infected and final size; write and return the summary."""
    baseline = table[table["parameter"] == "baseline"].iloc[0]
    lines = [
        "Sensitivity analysis summary (SEIR model)",
        "Elasticity = relative change of output / relative change of parameter,",
        "estimated from the +10% and -10% perturbations (relative parameter change 0.2).",
        f"Baseline: peak infected = {baseline['peak_infected']:.2f}, "
        f"final size = {baseline['final_size']:.2f}, "
        f"R0 = {baseline['basic_reproduction_number']:.4f}",
        "",
    ]
    ranking = []
    for name in SENSITIVITY_PARAMETERS:
        subset = table[table["parameter"] == name]
        up = subset[np.isclose(subset["perturbation_percent"], 10.0)]
        down = subset[np.isclose(subset["perturbation_percent"], -10.0)]
        if up.empty or down.empty:
            continue
        up, down = up.iloc[0], down.iloc[0]
        e_peak = _safe_ratio((up["peak_infected"] - down["peak_infected"]) / baseline["peak_infected"], 0.2)
        e_final = _safe_ratio((up["final_size"] - down["final_size"]) / baseline["final_size"], 0.2)
        ranking.append((name, e_peak, e_final))
        lines.append(f"{name}: elasticity(peak infected) = {e_peak:+.4f}, "
                     f"elasticity(final size) = {e_final:+.4f}")
    ranking.sort(key=lambda item: abs(item[1]) if np.isfinite(item[1]) else -1.0, reverse=True)
    if ranking:
        lines.append("")
        lines.append("Most influential parameter on peak infected: " + ranking[0][0])
    write_lines(path, lines)
    return lines


def compare_models(observed_infectious: Sequence[float], results: List[EstimationResult],
                   output_path: str) -> List[PredictionError]:
    """Compute MSE and MAE of each model's predicted infectious series against observations."""
    observed = np.asarray(observed_infectious, dtype=float)
    errors: List[PredictionError] = []
    for result in results:
        if result.predicted_infectious is None:
            continue
        predicted = np.asarray(result.predicted_infectious, dtype=float)
        n = min(observed.size, predicted.size)
        diff = predicted[:n] - observed[:n]
        errors.append(PredictionError(result.model_name,
                                      float(np.mean(diff ** 2)),
                                      float(np.mean(np.abs(diff)))))
    lines = ["Model prediction error comparison (active infectious cases I)", ""]
    lines.append(f"{'Model':<8}{'MSE':>22}{'MAE':>18}")
    for error in errors:
        lines.append(f"{error.model_name:<8}{error.mse:>22.6g}{error.mae:>18.6g}")
    if errors:
        best = min(errors, key=lambda e: e.mse)
        lines.append("")
        lines.append(f"Best prediction accuracy (lowest MSE): {best.model_name}")
    write_lines(output_path, lines)
    return errors


def compare_latent_infectiousness(base_config: Dict, output_path: str) -> LatentPeriodComparison:
    """Compare SEIR runs with and without infectiousness during the latent period."""
    without_cfg = dict(base_config)
    without_cfg["includes_latent_infectiousness"] = False
    with_cfg = dict(base_config)
    with_cfg["includes_latent_infectiousness"] = True

    res_without = SEIRModel(without_cfg).run_simulation()
    res_with = SEIRModel(with_cfg).run_simulation()

    def peak(result):
        index = int(np.argmax(result["I"]))
        return float(result["I"][index]), float(result["time"][index]), float(result["R"][-1])

    p_with, d_with, f_with = peak(res_with)
    p_without, d_without, f_without = peak(res_without)
    comparison = LatentPeriodComparison(p_with, p_without, d_with, d_without,
                                        f_with, f_without, output_path)
    lines = [
        "Latent-period infectiousness comparison (SEIR model)",
        f"Latent infectiousness weight (with latent infectiousness): "
        f"{with_cfg['latent_infectiousness']}",
        "",
        f"{'Scenario':<38}{'Peak infected':>16}{'Peak day':>10}{'Final size':>14}",
        f"{'Without infectiousness in latent period':<38}{p_without:>16.2f}{d_without:>10.1f}{f_without:>14.2f}",
        f"{'With infectiousness in latent period':<38}{p_with:>16.2f}{d_with:>10.1f}{f_with:>14.2f}",
        "",
        f"Peak difference (with - without): {p_with - p_without:+.2f}",
    ]
    write_lines(output_path, lines)
    return comparison


def write_analysis_summary(path: str, sections: List[Tuple[str, List[str]]]) -> str:
    """Write the analysis summary report with one heading per section."""
    lines = ["Analysis summary",
             f"Generated: {datetime.now().isoformat(timespec='seconds')}",
             ""]
    for title, body in sections:
        lines.append(f"== {title} ==")
        lines.extend(str(item) for item in body)
        lines.append("")
    return write_lines(path, lines)
