"""Model evaluation: prediction errors, model comparison, sensitivity and latent-period study."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from typing import Dict, List, Mapping, Optional

import numpy as np
import pandas as pd

from models.common import merge_config
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel
from reporting import ensure_parent_dir, write_lines

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")
OUTPUT_METRICS = ("peak_infectious", "time_to_peak", "final_recovered")


@dataclass
class PredictionError:
    """Mean squared error and mean absolute error of a prediction."""

    mse: float
    mae: float


@dataclass
class ModelComparison:
    """Comparison of several models by prediction error."""

    best_model_name: str
    conclusion: str
    errors: Dict[str, PredictionError] = field(default_factory=dict)


@dataclass
class LatentPeriodComparison:
    """Peak infectiousness with and without infectiousness during latency."""

    peak_infectious_with: float
    peak_infectious_without: float
    difference: float
    peak_time_with: float
    peak_time_without: float


def compute_prediction_error(observed, predicted) -> PredictionError:
    """Compute MSE and MAE between observed and predicted series.

    Raises:
        ValueError: If the series are empty or have different lengths.
    """
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.size == 0 or obs.shape != pred.shape:
        raise ValueError("observed and predicted series must be non-empty and of equal length")
    diff = pred - obs
    return PredictionError(float(np.mean(diff ** 2)), float(np.mean(np.abs(diff))))


def compare_models(observed, predictions: Mapping[str, np.ndarray], path: str) -> ModelComparison:
    """Compare model predictions against observations and write the report.

    Args:
        observed: Observed infectious series.
        predictions: Mapping model name -> predicted series.
        path: Output text file path.

    Returns:
        ``ModelComparison`` with the model of lowest MSE as the best model.

    Raises:
        ValueError: If no predictions are supplied.
    """
    if not predictions:
        raise ValueError("at least one model prediction is required")
    errors = {name: compute_prediction_error(observed, pred)
              for name, pred in predictions.items()}
    best = min(errors, key=lambda name: errors[name].mse)
    if len(errors) > 1:
        ordering = sorted(errors, key=lambda name: errors[name].mse)
        conclusion = (f"{best} has the lowest MSE ({errors[best].mse:.6e}) and is preferred; "
                      f"ranking by MSE: {', '.join(ordering)}.")
    else:
        conclusion = f"Only {best} was evaluated."
    lines = ["Model prediction error comparison (infectious cases)", ""]
    for name, err in errors.items():
        lines.append(f"{name}: MSE={err.mse:.6e}, MAE={err.mae:.6e}")
    lines += ["", f"Best model: {best}", f"Conclusion: {conclusion}"]
    write_lines(path, lines)
    return ModelComparison(best, conclusion, errors)


def _seir_metrics(result: dict) -> Dict[str, float]:
    """Summary metrics of one SEIR run."""
    infectious = result["I"]
    time = result["time"]
    peak_index = int(np.argmax(infectious))
    return {
        "peak_infectious": float(infectious[peak_index]),
        "time_to_peak": float(time[peak_index]),
        "final_recovered": float(result["R"][-1]),
    }


def run_sensitivity_analysis(base_config=None, perturbation: float = 0.1,
                             csv_path: str = "output/results/sensitivity_analysis.csv",
                             summary_path: str = "output/results/sensitivity_analysis_summary.txt"
                             ) -> pd.DataFrame:
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter in ``SENSITIVITY_PARAMETERS`` is decreased and increased by
    ``perturbation`` (relative). The elasticity is the relative change of an
    output metric divided by the relative perturbation.

    Returns:
        DataFrame of all records (also written to ``csv_path``).

    Raises:
        ValueError: If ``perturbation`` is not in (0, 1).
    """
    if not 0 < perturbation < 1:
        raise ValueError("perturbation must lie strictly between 0 and 1")
    base = merge_config(SEIR_DEFAULTS, base_config)
    base_metrics = _seir_metrics(SEIRModel(base).run_simulation())
    rows = []
    for param in SENSITIVITY_PARAMETERS:
        base_value = float(base[param])
        for ratio in (-perturbation, perturbation):
            cfg = dict(base)
            cfg[param] = base_value * (1.0 + ratio)
            metrics = _seir_metrics(SEIRModel(cfg).run_simulation())
            for metric in OUTPUT_METRICS:
                b_val, p_val = base_metrics[metric], metrics[metric]
                rel = (p_val - b_val) / b_val if b_val != 0 else float("nan")
                rows.append({
                    "parameter_name": param,
                    "base_value": base_value,
                    "perturbation_ratio": ratio,
                    "perturbed_value": cfg[param],
                    "output_metric": metric,
                    "base_output": b_val,
                    "perturbed_output": p_val,
                    "relative_change": rel,
                    "elasticity": rel / ratio if ratio != 0 else float("nan"),
                })
    df = pd.DataFrame(rows)
    ensure_parent_dir(csv_path)
    df.to_csv(csv_path, index=False, float_format="%.6g")

    lines = ["Sensitivity analysis summary (SEIR model)",
             f"Perturbation: +/-{perturbation:.0%} of each base value", ""]
    mean_abs = df.groupby(["output_metric", "parameter_name"])["elasticity"].apply(
        lambda s: float(s.abs().mean()))
    for metric in OUTPUT_METRICS:
        lines.append(f"{metric}:")
        values = mean_abs.loc[metric].dropna()
        for param, value in values.sort_values(ascending=False).items():
            lines.append(f"  {param}: mean |elasticity| = {value:.4f}")
        if not values.empty:
            lines.append(f"  most sensitive parameter: {values.idxmax()}")
        lines.append("")
    write_lines(summary_path, lines)
    return df


def compare_latent_infectiousness(base_config=None,
                                  path: str = "output/results/latent_period_comparison.txt"
                                  ) -> LatentPeriodComparison:
    """Compare SEIR runs with and without transmission during the latent period.

    Returns:
        ``LatentPeriodComparison`` (difference = with - without).
    """
    base = merge_config(SEIR_DEFAULTS, base_config)
    res_without = SEIRModel(dict(base, infectious_during_latency=False)).run_simulation()
    res_with = SEIRModel(dict(base, infectious_during_latency=True)).run_simulation()
    m_without = _seir_metrics(res_without)
    m_with = _seir_metrics(res_with)
    comparison = LatentPeriodComparison(
        peak_infectious_with=m_with["peak_infectious"],
        peak_infectious_without=m_without["peak_infectious"],
        difference=m_with["peak_infectious"] - m_without["peak_infectious"],
        peak_time_with=m_with["time_to_peak"],
        peak_time_without=m_without["time_to_peak"],
    )
    lines = [
        "Infectiousness during the incubation (latent) period",
        "",
        "Without latent infectiousness (only I transmits):",
        f"  peak infectious = {comparison.peak_infectious_without:.2f} at day {comparison.peak_time_without:.1f}",
        f"  final recovered = {m_without['final_recovered']:.2f}",
        "With latent infectiousness (E and I transmit):",
        f"  peak infectious = {comparison.peak_infectious_with:.2f} at day {comparison.peak_time_with:.1f}",
        f"  final recovered = {m_with['final_recovered']:.2f}",
        "",
        f"Difference in peak infectious (with - without): {comparison.difference:.2f}",
    ]
    write_lines(path, lines)
    return comparison
