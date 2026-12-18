"""Model evaluation: prediction error metrics, comparison, sensitivity and latent-period studies."""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Union

import numpy as np
import pandas as pd

from file_utils import write_text
from models.seir_model import SEIRModel

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "contact_rate")


@dataclass
class ModelEvaluation:
    """Prediction error metrics of one model against observations."""

    model_name: str
    mean_squared_error: float
    mean_absolute_error: float


def compute_error_metrics(observed: Sequence[float], predicted: Sequence[float]) -> tuple:
    """Return (MSE, MAE) between observed and predicted series."""
    obs = np.asarray(observed, dtype=float).ravel()
    pred = np.asarray(predicted, dtype=float).ravel()
    if obs.shape != pred.shape or obs.size == 0:
        raise ValueError("observed and predicted series must be non-empty and of equal length")
    if not (np.all(np.isfinite(obs)) and np.all(np.isfinite(pred))):
        raise ValueError("observed and predicted series must be finite")
    diff = pred - obs
    return float(np.mean(diff ** 2)), float(np.mean(np.abs(diff)))


def evaluate_models(observed: Sequence[float], predictions: Mapping[str, np.ndarray]) -> List[ModelEvaluation]:
    """Compute MSE and MAE for each model; sorted by MSE (best first)."""
    evaluations = []
    for name, pred in predictions.items():
        mse, mae = compute_error_metrics(observed, pred)
        evaluations.append(ModelEvaluation(name, mse, mae))
    return sorted(evaluations, key=lambda e: e.mean_squared_error)


def write_model_comparison(
    evaluations: Sequence[ModelEvaluation],
    observed_label: str,
    n_obs: int,
    path: Union[str, Path],
) -> Path:
    """Write the model comparison table and the best model to a text file."""
    lines = [
        "Model prediction accuracy comparison",
        f"Observed series: {observed_label}",
        f"Observations: {n_obs}",
        "",
        f"{'rank':<6}{'model':<12}{'MSE':>18}{'MAE':>18}",
    ]
    for rank, ev in enumerate(evaluations, start=1):
        lines.append(f"{rank:<6}{ev.model_name:<12}{ev.mean_squared_error:>18.6g}{ev.mean_absolute_error:>18.6g}")
    if evaluations:
        lines.append("")
        lines.append(f"Best model by MSE: {evaluations[0].model_name}")
    return write_text(path, lines)


def run_seir(config: Mapping[str, Any]) -> Dict[str, Any]:
    """Run the SEIR model with a configuration mapping."""
    return SEIRModel(dict(config)).run_simulation()


def summarize_seir(result: Mapping[str, Any]) -> Dict[str, float]:
    """Peak infectious count, peak day, maximum exposed and final epidemic size."""
    infectious = np.asarray(result["I"], dtype=float)
    peak_idx = int(np.argmax(infectious))
    return {
        "peak_infected": float(infectious[peak_idx]),
        "peak_day": float(np.asarray(result["time"])[peak_idx]),
        "max_exposed": float(np.max(result["E"])),
        "final_size": float(np.asarray(result["R"])[-1]),
    }


def _relative_change(new: float, base: float) -> float:
    return (new - base) / max(abs(base), 1e-12)


def sensitivity_analysis(
    base_config: Mapping[str, Any],
    perturbation: float,
    csv_path: Union[str, Path],
    summary_path: Union[str, Path],
) -> pd.DataFrame:
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter is perturbed by -perturbation and +perturbation (relative).
    impact_score = mean(|relative change in peak|, |relative change in final size|) / perturbation.
    """
    if not (0.0 < float(perturbation) < 1.0):
        raise ValueError("perturbation must be in (0, 1)")
    base_cfg = dict(base_config)
    base_summary = summarize_seir(run_seir(base_cfg))
    rows = []
    for param in SENSITIVITY_PARAMETERS:
        base_value = float(base_cfg[param])
        if base_value == 0.0:
            logger.info("Skipping sensitivity of %s (base value is zero)", param)
            continue
        for sign in (-1.0, 1.0):
            cfg = dict(base_cfg)
            value = base_value * (1.0 + sign * perturbation)
            cfg[param] = value
            summary = summarize_seir(run_seir(cfg))
            rel_peak = _relative_change(summary["peak_infected"], base_summary["peak_infected"])
            rel_final = _relative_change(summary["final_size"], base_summary["final_size"])
            impact = 0.5 * (abs(rel_peak) + abs(rel_final)) / perturbation
            rows.append(
                {
                    "parameter": param,
                    "perturbation": sign * perturbation,
                    "value": value,
                    "peak_infected": summary["peak_infected"],
                    "peak_day": summary["peak_day"],
                    "final_size": summary["final_size"],
                    "relative_change_peak": rel_peak,
                    "relative_change_final_size": rel_final,
                    "impact_score": impact,
                }
            )
    frame = pd.DataFrame(rows)
    csv_path = Path(csv_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(csv_path, index=False)

    ranking = frame.groupby("parameter")["impact_score"].mean().sort_values(ascending=False)
    lines = [
        "Sensitivity analysis summary (SEIR model)",
        f"Base peak infected: {base_summary['peak_infected']:.4f} at day {base_summary['peak_day']:.0f}",
        f"Base final epidemic size: {base_summary['final_size']:.4f}",
        f"Perturbation: +/-{perturbation:.2%}",
        "",
        "Parameters ranked by mean impact score:",
    ]
    for rank, (param, score) in enumerate(ranking.items(), start=1):
        lines.append(f"{rank}. {param}: mean impact score = {score:.4f}")
    lines.append("")
    lines.append("Impact score: relative output change per relative input change (higher = more sensitive).")
    write_text(summary_path, lines)
    return frame


def latent_period_comparison(
    base_config: Mapping[str, Any],
    infectivity_with_latent: float,
    path: Union[str, Path],
) -> Dict[str, Dict[str, float]]:
    """Compare SEIR without and with infectiousness during the incubation period."""
    if infectivity_with_latent < 0 or not math.isfinite(float(infectivity_with_latent)):
        raise ValueError("infectivity_with_latent must be a finite value >= 0")
    without_cfg = dict(base_config)
    without_cfg["latent_infectivity"] = 0.0
    with_cfg = dict(base_config)
    with_cfg["latent_infectivity"] = float(infectivity_with_latent)
    without = summarize_seir(run_seir(without_cfg))
    with_latent = summarize_seir(run_seir(with_cfg))
    lines = [
        "Latent-period infectiousness comparison (SEIR model)",
        f"Infectiousness of exposed relative to infectious: without = 0.0, with = {infectivity_with_latent:g}",
        "",
        f"{'metric':<22}{'without_latent':>18}{'with_latent':>18}{'difference':>18}",
    ]
    for key in ("peak_infected", "peak_day", "max_exposed", "final_size"):
        diff = with_latent[key] - without[key]
        lines.append(f"{key:<22}{without[key]:>18.4f}{with_latent[key]:>18.4f}{diff:>18.4f}")
    lines.append("")
    lines.append(
        "Including latent infectiousness "
        + ("increases" if with_latent["final_size"] > without["final_size"] else "does not increase")
        + " the final epidemic size."
    )
    write_text(path, lines)
    return {"without_latent": without, "with_latent": with_latent}
