"""Model prediction evaluation, sensitivity analysis and latent-period comparison."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from config import SEIR_CONFIG
from models.base import merge_config
from models.seir_model import SEIRModel

logger = logging.getLogger(__name__)

SEIR_SENSITIVE_PARAMS: Tuple[str, ...] = ("beta", "sigma", "gamma", "r")


@dataclass
class PredictionEvaluation:
    """Prediction error metrics of one model."""

    model_name: str
    mse: float
    mae: float


def compute_mse_mae(observed: Sequence[float], predicted: Sequence[float]) -> Tuple[float, float]:
    """Return (MSE, MAE) between observed and predicted series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: observed {obs.shape} vs predicted {pred.shape}")
    if obs.size == 0:
        raise ValueError("cannot compute errors on empty series")
    diff = pred - obs
    return float(np.mean(diff ** 2)), float(np.mean(np.abs(diff)))


def evaluate_predictions(
    observed: Sequence[float], predictions: Dict[str, Sequence[float]]
) -> List[PredictionEvaluation]:
    """Compute MSE and MAE for every named prediction series."""
    evaluations = []
    for name, predicted in predictions.items():
        mse, mae = compute_mse_mae(observed, predicted)
        evaluations.append(PredictionEvaluation(name, mse, mae))
    return evaluations


def write_model_comparison(
    path: Path | str,
    evaluations: Sequence[PredictionEvaluation],
    target_name: str = "active infected cases I",
) -> Path:
    """Write a model comparison ranked by MSE."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    ranked = sorted(evaluations, key=lambda e: e.mse)
    lines = [f"Model prediction comparison against {target_name}", "=" * 60]
    lines.append(f"{'model':<24}{'MSE':>18}{'MAE':>18}")
    for item in ranked:
        lines.append(f"{item.model_name:<24}{item.mse:>18.6g}{item.mae:>18.6g}")
    if ranked:
        lines.append("")
        lines.append(f"Best model by MSE: {ranked[0].model_name}")
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def summarize_series(
    infectious: Sequence[float], susceptible: Sequence[float], population: float
) -> Dict[str, float]:
    """Peak infected, peak day and total infected for one simulated run."""
    infected = np.asarray(infectious, dtype=float)
    susc = np.asarray(susceptible, dtype=float)
    peak_index = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[peak_index]),
        "peak_day": float(peak_index),
        "total_infected": float(population - susc[-1]),
        "final_susceptible": float(susc[-1]),
    }


def _seir_summary(config: Dict[str, Any]) -> Dict[str, float]:
    output = SEIRModel(config).run_simulation()
    return summarize_series(output["I"], output["S"], config["N"])


def sensitivity_analysis(
    base_config: Optional[Dict[str, Any]] = None,
    perturbations: Sequence[float] = (-0.2, -0.1, 0.1, 0.2),
    parameters: Sequence[str] = SEIR_SENSITIVE_PARAMS,
) -> pd.DataFrame:
    """One-at-a-time sensitivity of the SEIR outputs to relative parameter changes.

    Returns
    -------
    pandas.DataFrame
        One row per (parameter, perturbation) with peak and final-size changes.
    """
    base = merge_config(SEIR_CONFIG, base_config)
    base_summary = _seir_summary(base)
    rows = []
    for parameter in parameters:
        for delta in perturbations:
            if delta == 0:
                continue
            config = dict(base)
            config[parameter] = float(base[parameter]) * (1.0 + delta)
            summary = _seir_summary(config)
            rows.append({
                "parameter": parameter,
                "perturbation": delta,
                "parameter_value": config[parameter],
                "peak_infected": summary["peak_infected"],
                "peak_day": summary["peak_day"],
                "total_infected": summary["total_infected"],
                "peak_change": (summary["peak_infected"] - base_summary["peak_infected"])
                / base_summary["peak_infected"],
                "total_infected_change": (summary["total_infected"] - base_summary["total_infected"])
                / base_summary["total_infected"],
            })
    return pd.DataFrame(rows)


def write_sensitivity_outputs(
    frame: pd.DataFrame, csv_path: Path | str, summary_path: Path | str
) -> Tuple[Path, Path]:
    """Write the sensitivity table (CSV) and a ranked text summary."""
    csv_target = Path(csv_path)
    summary_target = Path(summary_path)
    csv_target.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(csv_target, index=False, float_format="%.6g")

    elasticity = {
        name: float(np.mean(group["peak_change"] / group["perturbation"]))
        for name, group in frame.groupby("parameter")
    }
    ranking = sorted(elasticity.items(), key=lambda item: abs(item[1]), reverse=True)
    lines = ["Sensitivity analysis summary (SEIR, peak infected)", "=" * 60]
    lines.append("Elasticity = mean relative change of peak / relative parameter change")
    for name, value in ranking:
        lines.append(f"{name:<10} elasticity = {value:+.4f}")
    if ranking:
        lines.append("")
        lines.append(f"Most influential parameter: {ranking[0][0]}")
    summary_target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return csv_target, summary_target


def latent_period_comparison(
    base_config: Optional[Dict[str, Any]] = None,
    infectious_factor: float = 1.0,
) -> Dict[str, Any]:
    """Compare SEIR with non-infectious versus infectious latent (exposed) individuals."""
    base = merge_config(SEIR_CONFIG, base_config)
    without = SEIRModel({**base, "exposed_infectiousness": 0.0}).run_simulation()
    with_inf = SEIRModel({**base, "exposed_infectiousness": infectious_factor}).run_simulation()
    summary_without = summarize_series(without["I"], without["S"], base["N"])
    summary_with = summarize_series(with_inf["I"], with_inf["S"], base["N"])
    return {
        "without_infectiousness": summary_without,
        "with_infectiousness": summary_with,
        "infectious_factor": float(infectious_factor),
        "peak_infected_difference": summary_with["peak_infected"] - summary_without["peak_infected"],
        "peak_day_difference": summary_with["peak_day"] - summary_without["peak_day"],
        "total_infected_difference": summary_with["total_infected"] - summary_without["total_infected"],
    }


def write_latent_period_comparison(path: Path | str, result: Dict[str, Any]) -> Path:
    """Write the latent-period comparison to a text file."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    without = result["without_infectiousness"]
    with_inf = result["with_infectiousness"]
    lines = [
        "Latent-period infectiousness comparison (SEIR)",
        "=" * 60,
        f"{'metric':<24}{'exposed not infectious':>24}{'exposed infectious':>22}",
        f"{'peak infected':<24}{without['peak_infected']:>24.2f}{with_inf['peak_infected']:>22.2f}",
        f"{'peak day':<24}{without['peak_day']:>24.0f}{with_inf['peak_day']:>22.0f}",
        f"{'total infected':<24}{without['total_infected']:>24.2f}{with_inf['total_infected']:>22.2f}",
        "",
        f"peak infected difference (with - without): {result['peak_infected_difference']:.4f}",
        f"peak day difference (with - without): {result['peak_day_difference']:.4f}",
        f"total infected difference (with - without): {result['total_infected_difference']:.4f}",
        f"infectiousness factor of exposed individuals: {result['infectious_factor']}",
    ]
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target
