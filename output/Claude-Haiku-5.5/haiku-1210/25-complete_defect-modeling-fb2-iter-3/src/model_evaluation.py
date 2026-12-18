"""Prediction error metrics, model comparison and latent-period (incubation infectiousness) study."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Mapping, Sequence, Union

import numpy as np

from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from parameter_estimation import (EstimationResult, build_seir_config,
                                  build_sir_config)
from report import write_lines
from validation import check_integer

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ModelEvaluation:
    """Prediction error of one model for one target series."""

    model_name: str
    target: str
    mse: float
    mae: float


def _paired(observed: Sequence[float], predicted: Sequence[float]) -> Tuple[np.ndarray, np.ndarray]:
    """Validate and return observed/predicted arrays of equal length."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted series must have the same length")
    if obs.size == 0:
        raise ValueError("empty series")
    if not (np.all(np.isfinite(obs)) and np.all(np.isfinite(pred))):
        raise ValueError("series contain non-finite values")
    return obs, pred


def mean_squared_error(observed: Sequence[float], predicted: Sequence[float]) -> float:
    """Mean squared error."""
    obs, pred = _paired(observed, predicted)
    return float(np.mean((obs - pred) ** 2))


def mean_absolute_error(observed: Sequence[float], predicted: Sequence[float]) -> float:
    """Mean absolute error."""
    obs, pred = _paired(observed, predicted)
    return float(np.mean(np.abs(obs - pred)))


def persistence_baseline(series: Sequence[float]) -> np.ndarray:
    """Naive forecast: each day equals the previous observed day."""
    arr = np.asarray(series, dtype=float)
    return np.concatenate([[arr[0]], arr[:-1]])


def build_fitted_predictions(estimates: Mapping[str, EstimationResult],
                             observed: Mapping, population: int) -> Dict[str, Dict[str, np.ndarray]]:
    """Simulate the fitted SIR and SEIR models over the observed period."""
    days = len(observed["I"]) - 1
    predictions: Dict[str, Dict[str, np.ndarray]] = {}
    if "SIR" in estimates:
        sim = SIRModel(build_sir_config(estimates["SIR"], population, observed, days)).run_simulation()
        predictions["SIR (fitted)"] = {"I": sim["I"], "R": sim["R"]}
    if "SEIR" in estimates:
        sim = SEIRModel(build_seir_config(estimates["SEIR"], population, observed, days)).run_simulation()
        predictions["SEIR (fitted)"] = {"I": sim["I"], "R": sim["R"]}
    predictions["Persistence baseline"] = {
        "I": persistence_baseline(observed["I"]),
        "R": persistence_baseline(observed["R"]),
    }
    return predictions


def evaluate_predictions(observed: Mapping, predictions: Mapping[str, Mapping[str, Sequence[float]]]
                         ) -> List[ModelEvaluation]:
    """Compute MSE and MAE of every model for the infectious (I) and removed (R) series."""
    evaluations: List[ModelEvaluation] = []
    for model_name, series in predictions.items():
        for target in ("I", "R"):
            evaluations.append(ModelEvaluation(
                model_name=model_name,
                target=target,
                mse=mean_squared_error(observed[target], series[target]),
                mae=mean_absolute_error(observed[target], series[target]),
            ))
    return evaluations


def write_model_comparison(evaluations: Sequence[ModelEvaluation],
                           path: Union[str, Path]) -> Path:
    """Write the error table and the best model per target."""
    lines = ["Model comparison (in-sample prediction error)", "=" * 60,
             f"{'model':<24s}{'target':<8s}{'MSE':>18s}{'MAE':>14s}"]
    for item in evaluations:
        lines.append(f"{item.model_name:<24s}{item.target:<8s}{item.mse:>18.2f}{item.mae:>14.2f}")
    lines.append("")
    lines.append("Conclusions")
    for target in ("I", "R"):
        subset = [item for item in evaluations if item.target == target]
        if subset:
            best = min(subset, key=lambda item: item.mse)
            lines.append(f"  Lowest MSE for {target}: {best.model_name} (MSE {best.mse:.2f}, "
                         f"MAE {best.mae:.2f})")
    return write_lines(path, lines)


def _metrics(result: Mapping[str, np.ndarray], population: int) -> Dict[str, float]:
    """Peak infectious count, peak day and cumulative infections of a SEIR run."""
    infectious = np.asarray(result["I"], dtype=float)
    peak_day = int(np.argmax(infectious))
    return {
        "peak_infectious": float(infectious[peak_day]),
        "peak_day": float(peak_day),
        "final_recovered": float(result["R"][-1]),
        "total_infected": float(population - result["S"][-1]),
    }


def compare_latent_infectiousness(base_config: Mapping, path: Union[str, Path]) -> Dict[str, Dict[str, float]]:
    """Compare SEIR runs without (k=0) and with (k=1) transmission during the incubation period."""
    population = check_integer("N", base_config.get("N", 10000), minimum=1)
    scenarios = {
        "without infectiousness in incubation (k=0)": 0.0,
        "with infectiousness in incubation (k=1)": 1.0,
    }
    outcomes: Dict[str, Dict[str, float]] = {}
    for label, factor in scenarios.items():
        config = dict(base_config)
        config["latent_infectiousness"] = factor
        outcomes[label] = _metrics(SEIRModel(config).run_simulation(), population)

    labels = list(scenarios)
    without, with_latent = outcomes[labels[0]], outcomes[labels[1]]
    lines = ["Latent period comparison: infectiousness during incubation", "=" * 60,
             f"Population N = {population}", ""]
    for label in labels:
        values = outcomes[label]
        lines.append(label)
        lines.append(f"  peak infectious     = {values['peak_infectious']:.2f}")
        lines.append(f"  peak day            = {values['peak_day']:.0f}")
        lines.append(f"  final recovered     = {values['final_recovered']:.2f}")
        lines.append(f"  total infected      = {values['total_infected']:.2f}")
        lines.append("")
    lines.append("Difference (with minus without)")
    lines.append(f"  peak infectious     : {with_latent['peak_infectious'] - without['peak_infectious']:+.2f}")
    lines.append(f"  total infected      : {with_latent['total_infected'] - without['total_infected']:+.2f}")
    lines.append(f"  peak day shift      : {with_latent['peak_day'] - without['peak_day']:+.0f}")
    write_lines(path, lines)
    return outcomes
