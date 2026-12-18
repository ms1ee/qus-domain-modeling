"""Prediction error metrics, parameter sensitivity and latent-period comparison."""

from __future__ import annotations

import datetime as dt
import logging
from dataclasses import dataclass, field
from typing import Mapping

import numpy as np

from models.seir_model import SEIRModel
from validation import require_positive

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")


@dataclass
class PredictionError:
    """Mean squared error and mean absolute error of a prediction."""

    mse: float
    mae: float


def compute_prediction_error(observed, predicted) -> PredictionError:
    """MSE and MAE between an observed and a predicted series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: observed {obs.shape} vs predicted {pred.shape}")
    if obs.size == 0:
        raise ValueError("cannot compute errors on empty series")
    difference = pred - obs
    return PredictionError(mse=float(np.mean(difference ** 2)),
                           mae=float(np.mean(np.abs(difference))))


@dataclass
class ModelEvaluation:
    """Comparison of several models against observed channels."""

    evaluation_date: dt.date
    best_model_name: str
    rows: list = field(default_factory=list)


def evaluate_models(observed: Mapping[str, np.ndarray],
                    predictions: Mapping[str, Mapping[str, np.ndarray]]) -> ModelEvaluation:
    """Compare models channel by channel (e.g. "I", "R").

    A model is ranked by the mean of its per-channel MSE values. Models may
    predict only a subset of the channels.
    """
    rows = []
    model_scores = {}
    for model_name, channels in predictions.items():
        mses, maes = [], []
        for channel, predicted in channels.items():
            if channel not in observed:
                continue
            error = compute_prediction_error(observed[channel], predicted)
            rows.append({"model": model_name, "channel": channel,
                         "mse": error.mse, "mae": error.mae})
            mses.append(error.mse)
            maes.append(error.mae)
        if mses:
            model_scores[model_name] = (float(np.mean(mses)), float(np.mean(maes)))
            rows.append({"model": model_name, "channel": "mean",
                         "mse": model_scores[model_name][0],
                         "mae": model_scores[model_name][1]})
    if not model_scores:
        raise ValueError("no overlapping channels between observations and predictions")
    best = min(model_scores, key=lambda name: model_scores[name][0])
    logger.info("Best model by mean MSE: %s", best)
    return ModelEvaluation(evaluation_date=dt.date.today(), best_model_name=best, rows=rows)


def _seir_outcomes(config: dict) -> dict:
    """Peak infectious count, peak day and final epidemic size of one SEIR run."""
    result = SEIRModel(config).run_simulation()
    infectious = result["I"]
    return {
        "peak_infectious": float(infectious.max()),
        "peak_day": int(np.argmax(infectious)),
        "final_size": float(result["R"][-1]),
    }


def run_sensitivity_analysis(base_config: dict, perturbation_ratio: float = 0.1) -> list:
    """One-at-a-time sensitivity of SEIR outcomes to beta, sigma, gamma and r.

    Each parameter is perturbed by -ratio and +ratio. The sensitivity index is
    the relative change of the output divided by the relative change of the
    parameter. Returns a list of row dictionaries (baseline row first).
    """
    ratio = require_positive(perturbation_ratio, "perturbation_ratio")
    base_outcome = _seir_outcomes(base_config)
    rows = [{
        "parameter": "baseline", "perturbation_ratio": 0.0,
        "parameter_value": float("nan"),
        "peak_infectious": base_outcome["peak_infectious"],
        "final_size": base_outcome["final_size"],
        "peak_sensitivity_index": 0.0, "final_size_sensitivity_index": 0.0,
    }]
    base_peak = base_outcome["peak_infectious"]
    base_final = base_outcome["final_size"]
    for name in SENSITIVITY_PARAMETERS:
        if name not in base_config:
            continue
        base_value = float(base_config[name])
        for sign in (-1.0, 1.0):
            signed_ratio = sign * ratio
            config = dict(base_config)
            config[name] = base_value * (1.0 + signed_ratio)
            outcome = _seir_outcomes(config)
            peak_index = _index(outcome["peak_infectious"], base_peak, signed_ratio)
            final_index = _index(outcome["final_size"], base_final, signed_ratio)
            rows.append({
                "parameter": name,
                "perturbation_ratio": signed_ratio,
                "parameter_value": config[name],
                "peak_infectious": outcome["peak_infectious"],
                "final_size": outcome["final_size"],
                "peak_sensitivity_index": peak_index,
                "final_size_sensitivity_index": final_index,
            })
    return rows


def _index(output: float, base_output: float, relative_input: float) -> float:
    """Normalised sensitivity index (relative output change / relative input change)."""
    if base_output == 0.0 or relative_input == 0.0:
        return 0.0
    return float((output - base_output) / base_output / relative_input)


@dataclass
class LatentPeriodComparison:
    """Effect of infectiousness during the incubation (latent) period."""

    infectious_during_latent_period: bool
    outcome_difference: float
    details: dict = field(default_factory=dict)


def compare_latent_infectiousness(base_config: dict, latent_factor: float = 1.0) -> LatentPeriodComparison:
    """Compare SEIR outcomes without and with transmission from exposed individuals.

    ``outcome_difference`` is the final epidemic size with latent transmission
    minus the final size without it.
    """
    factor = float(latent_factor)
    if factor < 0:
        raise ValueError("latent_factor must be >= 0")
    without = _seir_outcomes(dict(base_config, latent_infectiousness=0.0))
    with_latent = _seir_outcomes(dict(base_config, latent_infectiousness=factor))
    return LatentPeriodComparison(
        infectious_during_latent_period=factor > 0,
        outcome_difference=with_latent["final_size"] - without["final_size"],
        details={"without_latent": without, "with_latent": with_latent,
                 "latent_factor": factor},
    )
