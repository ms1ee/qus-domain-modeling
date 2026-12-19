"""Prediction-error metrics, model comparison and latent-period infectiousness study."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Dict, List

import numpy as np

from config import LATENT_INFECTIVITY_SCENARIO, SEIR_DEFAULTS
from models.seir_model import SEIRModel
from parameter_estimation import EstimationResult
from utils import ensure_dir, get_logger

logger = get_logger()

COMPARISON_TARGET = "I"


def mean_squared_error(observed, predicted) -> float:
    """Mean squared error between two equally long arrays."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: {obs.shape} vs {pred.shape}")
    return float(np.mean((obs - pred) ** 2))


def mean_absolute_error(observed, predicted) -> float:
    """Mean absolute error between two equally long arrays."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: {obs.shape} vs {pred.shape}")
    return float(np.mean(np.abs(obs - pred)))


@dataclass
class ModelEvaluation:
    """Prediction accuracy of one model on the common comparison target (I)."""

    model_name: str
    mse: float
    mae: float
    per_compartment: Dict[str, Dict[str, float]] = field(default_factory=dict)


def evaluate_models(observed: Dict[str, np.ndarray], results: List[EstimationResult]) -> List[ModelEvaluation]:
    """Compute MSE and MAE for every model on the infectious series, plus per-compartment metrics."""
    evaluations = []
    for res in results:
        per = {}
        for key in res.targets:
            per[key] = {
                "mse": mean_squared_error(observed[key], res.predicted[key]),
                "mae": mean_absolute_error(observed[key], res.predicted[key]),
            }
        evaluations.append(
            ModelEvaluation(
                model_name=res.model_name,
                mse=per[COMPARISON_TARGET]["mse"],
                mae=per[COMPARISON_TARGET]["mae"],
                per_compartment=per,
            )
        )
    return evaluations


def write_model_comparison(evaluations: List[ModelEvaluation], path: str) -> str:
    """Write the model comparison table and return the name of the best model (lowest MSE)."""
    parent = os.path.dirname(path)
    if parent:
        ensure_dir(parent)
    lines = [
        "Model prediction accuracy comparison",
        "=" * 64,
        f"Comparison target: infectious series ({COMPARISON_TARGET})",
        "",
        f"{'Model':<10s}{'MSE':>16s}{'MAE':>16s}",
    ]
    for ev in evaluations:
        lines.append(f"{ev.model_name:<10s}{ev.mse:>16.4f}{ev.mae:>16.4f}")
    lines.append("")
    for ev in evaluations:
        for key, metrics in ev.per_compartment.items():
            lines.append(
                f"{ev.model_name} [{key}]: MSE={metrics['mse']:.4f}, MAE={metrics['mae']:.4f}"
            )
    best = min(evaluations, key=lambda e: e.mse) if evaluations else None
    lines.append("")
    if best is not None:
        lines.append(f"Best model by MSE on the infectious series: {best.model_name}")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("model comparison written to %s", path)
    return best.model_name if best is not None else ""


@dataclass
class LatentPeriodComparison:
    """Outcome of one latent-period infectiousness scenario."""

    scenario_name: str
    difference_metric: float
    peak_infectious: float
    peak_time_days: float
    final_recovered: float


def _summarize_seir(result: Dict) -> Dict[str, float]:
    infectious = np.asarray(result["I"], dtype=float)
    times = np.asarray(result["time"], dtype=float)
    idx = int(np.argmax(infectious))
    return {
        "peak_infectious": float(infectious[idx]),
        "peak_time_days": float(times[idx]),
        "final_recovered": float(result["R"][-1]),
    }


def compare_latent_infectiousness(base_config=None, latent_infectivity=None) -> List[LatentPeriodComparison]:
    """Compare SEIR with and without infectiousness during the incubation period.

    The difference metric of the latent scenario is the relative change (%) in
    the final epidemic size (recovered count at the end) with respect to the
    baseline in which exposed individuals are not infectious.
    """
    eps = LATENT_INFECTIVITY_SCENARIO if latent_infectivity is None else float(latent_infectivity)
    base_cfg = {**SEIR_DEFAULTS, **dict(base_config or {})}
    base_cfg["latent_infectivity"] = 0.0
    latent_cfg = {**base_cfg, "latent_infectivity": eps}

    base_summary = _summarize_seir(SEIRModel(base_cfg).run_simulation())
    latent_summary = _summarize_seir(SEIRModel(latent_cfg).run_simulation())

    base_final = base_summary["final_recovered"]
    if base_final != 0.0:
        relative = (latent_summary["final_recovered"] - base_final) / base_final * 100.0
    else:
        relative = 0.0
    return [
        LatentPeriodComparison(
            scenario_name="no_latent_infectiousness",
            difference_metric=0.0,
            **base_summary,
        ),
        LatentPeriodComparison(
            scenario_name=f"latent_infectiousness_eps_{eps:g}",
            difference_metric=relative,
            **latent_summary,
        ),
    ]


def write_latent_comparison(rows: List[LatentPeriodComparison], path: str) -> str:
    """Write the latent-period comparison results to a text file."""
    parent = os.path.dirname(path)
    if parent:
        ensure_dir(parent)
    lines = [
        "Latent-period infectiousness comparison (SEIR)",
        "=" * 64,
        "difference_metric: relative change (%) of the final recovered count "
        "with respect to the baseline scenario",
        "",
        f"{'scenario':<34s}{'difference(%)':>16s}{'peak_I':>14s}{'peak_day':>12s}{'final_R':>14s}",
    ]
    for row in rows:
        lines.append(
            f"{row.scenario_name:<34s}{row.difference_metric:>16.4f}"
            f"{row.peak_infectious:>14.2f}{row.peak_time_days:>12.1f}{row.final_recovered:>14.2f}"
        )
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("latent-period comparison written to %s", path)
    return path
