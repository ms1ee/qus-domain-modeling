"""Prediction error metrics, model comparison and latent-period comparison (PRD 2.5)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence

import numpy as np

from models.seir_model import SEIRModel

logger = logging.getLogger(__name__)


@dataclass
class ModelEvaluation:
    """Prediction error metrics for one model."""

    model_name: str
    mse: float
    mae: float


def _align(observed, predicted) -> tuple:
    """Return observed and predicted arrays of equal length and checked values."""
    obs = np.asarray(observed, dtype=float).ravel()
    pred = np.asarray(predicted, dtype=float).ravel()
    if obs.size == 0 or pred.size == 0:
        raise ValueError("empty series cannot be evaluated")
    if obs.size != pred.size:
        logger.warning("series lengths differ (%d vs %d); truncating", obs.size, pred.size)
    n = min(obs.size, pred.size)
    obs, pred = obs[:n], pred[:n]
    if not (np.all(np.isfinite(obs)) and np.all(np.isfinite(pred))):
        raise ValueError("series contain non-finite values")
    return obs, pred


def mean_squared_error(observed, predicted) -> float:
    """Mean squared error between observed and predicted series."""
    obs, pred = _align(observed, predicted)
    return float(np.mean((pred - obs) ** 2))


def mean_absolute_error(observed, predicted) -> float:
    """Mean absolute error between observed and predicted series."""
    obs, pred = _align(observed, predicted)
    return float(np.mean(np.abs(pred - obs)))


def evaluate_predictions(
    observed: Sequence[float],
    predictions: Mapping[str, Sequence[float]],
) -> List[ModelEvaluation]:
    """Compute MSE and MAE for each named prediction series."""
    evaluations = []
    for name, predicted in predictions.items():
        evaluations.append(
            ModelEvaluation(
                model_name=name,
                mse=mean_squared_error(observed, predicted),
                mae=mean_absolute_error(observed, predicted),
            )
        )
    return evaluations


def best_model(evaluations: Sequence[ModelEvaluation]) -> ModelEvaluation:
    """Return the evaluation with the smallest MSE."""
    if not evaluations:
        raise ValueError("no evaluations to compare")
    return min(evaluations, key=lambda item: item.mse)


def write_model_comparison(
    evaluations: Sequence[ModelEvaluation],
    path,
    observed_label: str = "cumulative_confirmed",
) -> Path:
    """Write the MSE/MAE table and the best model to a text file."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Model prediction accuracy",
        "=" * 40,
        f"Observed series: {observed_label}",
        "",
        f"{'model':<10}{'MSE':>20}{'MAE':>20}",
    ]
    for item in evaluations:
        lines.append(f"{item.model_name:<10}{item.mse:>20.6g}{item.mae:>20.6g}")
    if evaluations:
        winner = best_model(evaluations)
        lines.append("")
        lines.append(f"Best model by MSE: {winner.model_name}")
    file_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return file_path


def _epidemic_metrics(result: Dict[str, object]) -> Dict[str, float]:
    """Peak and final-size metrics of an SEIR run."""
    infectious = np.asarray(result["I"], dtype=float)
    time = np.asarray(result["time"], dtype=float)
    recovered = np.asarray(result["R"], dtype=float)
    peak_index = int(np.argmax(infectious))
    return {
        "peak_infectious": float(infectious[peak_index]),
        "peak_day": float(time[peak_index]),
        "final_recovered": float(recovered[-1]),
        "final_cumulative": float(infectious[-1] + recovered[-1]),
    }


def compare_latent_period(
    base_config: Mapping[str, object],
    observed: Optional[Sequence[float]] = None,
) -> Dict[str, Dict[str, float]]:
    """Compare SEIR runs with and without infectiousness in the latent period.

    Args:
        base_config: SEIR configuration (latent flag is overridden).
        observed: optional cumulative observations to compare against (I + R).

    Returns:
        mapping label -> metrics dictionary.
    """
    comparison: Dict[str, Dict[str, float]] = {}
    variants = (
        ("without_latent_infectiousness", False),
        ("with_latent_infectiousness", True),
    )
    for label, flag in variants:
        config = dict(base_config)
        config["latent_period_infectious"] = flag
        result = SEIRModel(config).run_simulation()
        metrics = _epidemic_metrics(result)
        cumulative = np.asarray(result["I"], dtype=float) + np.asarray(result["R"], dtype=float)
        metrics["R0_basic"] = float(result["R0_basic"])
        if observed is not None:
            metrics["mse_vs_observed"] = mean_squared_error(observed, cumulative)
            metrics["mae_vs_observed"] = mean_absolute_error(observed, cumulative)
        comparison[label] = metrics
    return comparison


def write_latent_period_comparison(comparison: Mapping[str, Mapping[str, float]], path) -> Path:
    """Write the latent-period comparison table to a text file."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Latent-period infectiousness comparison (SEIR)",
        "=" * 50,
    ]
    for label, metrics in comparison.items():
        lines.append(f"{label}:")
        for key, value in metrics.items():
            lines.append(f"  {key}: {value:.6g}")
        lines.append("")
    file_path.write_text("\n".join(lines), encoding="utf-8")
    return file_path
