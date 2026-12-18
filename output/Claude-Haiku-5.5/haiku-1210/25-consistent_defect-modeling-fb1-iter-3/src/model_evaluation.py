"""Sensitivity analysis, prediction-error metrics and latent-period comparison."""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

from file_utils import write_lines
from models.base import merge_config
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")
VARIATION_PERCENTS = (-20, -10, 10, 20)


@dataclass
class ErrorMetrics:
    """Prediction errors of one model against the observed data."""

    model_name: str
    mse: float
    mae: float
    mse_i: float
    mae_i: float
    mse_r: float
    mae_r: float


def summarize_trajectory(result: Dict[str, object], population: float) -> Dict[str, float]:
    """Peak infectious count, its day, and final epidemic size (N - S at the end)."""
    infectious = np.asarray(result["I"], dtype=float)
    time = np.asarray(result["time"], dtype=float)
    susceptible = np.asarray(result["S"], dtype=float)
    peak_index = int(np.argmax(infectious))
    return {
        "peak_infectious": float(infectious[peak_index]),
        "peak_day": float(time[peak_index]),
        "final_size": float(population - susceptible[-1]),
    }


def run_sensitivity_analysis(
    base_config: Optional[dict] = None,
    parameters: Sequence[str] = SENSITIVITY_PARAMETERS,
    variations: Sequence[int] = VARIATION_PERCENTS,
    output_csv=None,
    summary_path=None,
) -> pd.DataFrame:
    """One-at-a-time sensitivity analysis of the SEIR model outputs.

    Each parameter is varied by the given percentages; peak infections, peak day,
    final size and R0 are recorded for every run.
    """
    base = merge_config(SEIR_DEFAULTS, base_config)
    rows: List[Dict[str, float]] = []

    def evaluate(config: dict, parameter: str, variation: float, value: float) -> None:
        model = SEIRModel(config)
        stats = summarize_trajectory(model.run_simulation(), model.N)
        rows.append(
            {
                "parameter": parameter,
                "variation_percent": variation,
                "parameter_value": value,
                "peak_infectious": stats["peak_infectious"],
                "peak_day": stats["peak_day"],
                "final_size": stats["final_size"],
                "R0_basic": model.basic_reproduction_number,
            }
        )

    evaluate(base, "baseline", 0.0, float("nan"))
    for parameter in parameters:
        if parameter not in base:
            raise ValueError(f"unknown parameter for sensitivity analysis: {parameter}")
        for variation in variations:
            config = dict(base)
            config[parameter] = float(base[parameter]) * (1.0 + variation / 100.0)
            evaluate(config, parameter, float(variation), config[parameter])

    table = pd.DataFrame(rows)
    if output_csv is not None:
        target = str(output_csv)
        table.to_csv(target, index=False)
    if summary_path is not None:
        write_lines(summary_path, _sensitivity_summary_lines(table, parameters))
    return table


def _sensitivity_index(table: pd.DataFrame, parameter: str, metric: str) -> float:
    """Elasticity: relative output change per relative input change (+/-10%)."""
    base_value = float(table.loc[table["parameter"] == "baseline", metric].iloc[0])
    subset = table[table["parameter"] == parameter]
    up = float(subset.loc[subset["variation_percent"] == 10.0, metric].iloc[0])
    down = float(subset.loc[subset["variation_percent"] == -10.0, metric].iloc[0])
    if base_value == 0:
        return float("nan")
    return ((up - down) / base_value) / 0.2


def _sensitivity_summary_lines(table: pd.DataFrame, parameters: Sequence[str]) -> List[str]:
    lines = ["Sensitivity analysis summary (SEIR model)", "=" * 44]
    baseline = table[table["parameter"] == "baseline"].iloc[0]
    lines.append(
        f"Baseline: peak infectious={baseline['peak_infectious']:.2f}, "
        f"peak day={baseline['peak_day']:.1f}, final size={baseline['final_size']:.2f}, "
        f"R0={baseline['R0_basic']:.3f}"
    )
    lines.append("")
    lines.append(f"{'Parameter':<12}{'Elasticity(peak)':>20}{'Elasticity(final)':>22}")
    most_influential = None
    best_magnitude = -1.0
    for parameter in parameters:
        peak_e = _sensitivity_index(table, parameter, "peak_infectious")
        final_e = _sensitivity_index(table, parameter, "final_size")
        lines.append(f"{parameter:<12}{peak_e:>20.4f}{final_e:>22.4f}")
        magnitude = abs(final_e) if not math.isnan(final_e) else 0.0
        if magnitude > best_magnitude:
            best_magnitude = magnitude
            most_influential = parameter
    lines.append("")
    lines.append(f"Most influential parameter on final size: {most_influential}")
    return lines


def prediction_errors(observed, predicted) -> tuple:
    """Return (MSE, MAE) between observed and predicted series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted series must have the same shape")
    error = pred - obs
    return float(np.mean(error ** 2)), float(np.mean(np.abs(error)))


def compare_models(
    observed_i,
    observed_r,
    predictions: Dict[str, Dict[str, np.ndarray]],
    output_path,
) -> List[ErrorMetrics]:
    """Compare model predictions of I and R with MSE and MAE; write the comparison file."""
    if not predictions:
        raise ValueError("at least one model prediction is required")
    obs_i = np.asarray(observed_i, dtype=float)
    obs_r = np.asarray(observed_r, dtype=float)
    metrics: List[ErrorMetrics] = []
    for name, prediction in predictions.items():
        mse_i, mae_i = prediction_errors(obs_i, prediction["I"])
        mse_r, mae_r = prediction_errors(obs_r, prediction["R"])
        combined_obs = np.concatenate([obs_i, obs_r])
        combined_pred = np.concatenate([prediction["I"], prediction["R"]])
        mse, mae = prediction_errors(combined_obs, combined_pred)
        metrics.append(ErrorMetrics(name, mse, mae, mse_i, mae_i, mse_r, mae_r))

    best = min(metrics, key=lambda item: item.mse)
    lines = ["Model comparison (prediction errors vs observed data)", "=" * 60]
    lines.append(
        f"{'Model':<10}{'MSE_all':>16}{'MAE_all':>16}{'MSE_I':>16}{'MAE_I':>16}{'MSE_R':>16}{'MAE_R':>16}"
    )
    for item in metrics:
        lines.append(
            f"{item.model_name:<10}{item.mse:>16.4f}{item.mae:>16.4f}{item.mse_i:>16.4f}"
            f"{item.mae_i:>16.4f}{item.mse_r:>16.4f}{item.mae_r:>16.4f}"
        )
    lines.append("")
    lines.append(f"Best model (lowest MSE): {best.model_name}")
    write_lines(output_path, lines)
    return metrics


def latent_period_comparison(base_config: Optional[dict], output_path) -> Dict[str, Dict[str, float]]:
    """Compare SEIR runs without and with infectiousness during the latent period."""
    base = merge_config(SEIR_DEFAULTS, base_config)
    scenarios = {
        "without_latent_infectiousness": 0.0,
        "with_latent_infectiousness": 1.0,
    }
    results: Dict[str, Dict[str, float]] = {}
    for label, latent_value in scenarios.items():
        config = dict(base)
        config["latent_infectious"] = latent_value
        model = SEIRModel(config)
        stats = summarize_trajectory(model.run_simulation(), model.N)
        stats["R0_basic"] = model.basic_reproduction_number
        results[label] = stats

    lines = ["Latent period infectiousness comparison (SEIR)", "=" * 50]
    for label, stats in results.items():
        lines.append(label)
        lines.append(f"  peak infectious : {stats['peak_infectious']:.4f}")
        lines.append(f"  peak day        : {stats['peak_day']:.1f}")
        lines.append(f"  final size      : {stats['final_size']:.4f}")
        lines.append(f"  R0 (basic)      : {stats['R0_basic']:.4f}")
    without = results["without_latent_infectiousness"]["final_size"]
    with_latent = results["with_latent_infectiousness"]["final_size"]
    lines.append("")
    lines.append(f"Additional final size due to latent infectiousness: {with_latent - without:.4f}")
    write_lines(output_path, lines)
    return results
