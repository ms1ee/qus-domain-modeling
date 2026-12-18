"""Model evaluation: sensitivity analysis, prediction errors, latent-period,
isolation and spatial strategy comparisons."""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.spatial_brownian_model import IsolationStrategy, SpatialBrownianModel

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "contact_rate")
SENSITIVITY_METRICS = ("peak_infectious", "final_size")


@dataclass
class SensitivityAnalysis:
    """Impact of a parameter perturbation on an output metric."""

    parameterName: str
    perturbationRatio: float
    outputMetric: str
    impact: float
    baselineValue: float
    perturbedValue: float


@dataclass
class PredictionError:
    """Prediction error of one model against the observed data."""

    modelName: str
    mse: float
    mae: float
    mseRecovered: float = math.nan
    maeRecovered: float = math.nan


@dataclass
class ModelComparison:
    """Summary of a comparison between several models."""

    comparisonName: str
    bestModelName: str
    conclusion: str


@dataclass
class LatentPeriodComparison:
    """SEIR outcome with or without infectiousness during the latent period."""

    withInfectiousness: bool
    peakInfectious: float
    totalInfected: float
    basicReproductionNumber: float = 0.0


def seir_metrics(result: Mapping[str, np.ndarray], population: float) -> Dict[str, float]:
    """Peak infectious count and final epidemic size of an SEIR run."""
    return {
        "peak_infectious": float(np.max(result["I"])),
        "final_size": float(population - result["S"][-1]),
    }


def run_sensitivity_analysis(base_config: Mapping, perturbation: float = 0.1) -> List[SensitivityAnalysis]:
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter is scaled by (1 - perturbation) and (1 + perturbation). The
    impact is the relative change of the output divided by the relative change
    of the input (an elasticity).
    """
    if not 0 < perturbation < 1:
        raise ValueError("perturbation must lie in (0, 1)")
    base_model = SEIRModel(dict(base_config))
    population = base_model.N
    base_metrics = seir_metrics(base_model.run_simulation(), population)
    rows: List[SensitivityAnalysis] = []
    for param in SENSITIVITY_PARAMETERS:
        base_value = float(base_config[param])
        for ratio in (1.0 - perturbation, 1.0 + perturbation):
            cfg = dict(base_config)
            cfg[param] = base_value * ratio
            metrics = seir_metrics(SEIRModel(cfg).run_simulation(), population)
            for metric in SENSITIVITY_METRICS:
                base = base_metrics[metric]
                perturbed = metrics[metric]
                relative_output = (perturbed - base) / base if abs(base) > 1e-12 else 0.0
                impact = relative_output / (ratio - 1.0)
                rows.append(SensitivityAnalysis(
                    parameterName=param,
                    perturbationRatio=round(ratio, 6),
                    outputMetric=metric,
                    impact=float(impact),
                    baselineValue=float(base),
                    perturbedValue=float(perturbed),
                ))
    return rows


def _error_metrics(observed: np.ndarray, predicted: np.ndarray) -> Tuple[float, float]:
    """Mean squared error and mean absolute error over finite pairs."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not np.any(mask):
        return math.nan, math.nan
    diff = pred[mask] - obs[mask]
    return float(np.mean(diff ** 2)), float(np.mean(np.abs(diff)))


def compare_prediction_errors(
    observed_infectious: np.ndarray,
    observed_recovered: Optional[np.ndarray],
    predictions: Mapping[str, Mapping[str, np.ndarray]],
) -> Tuple[List[PredictionError], ModelComparison]:
    """MSE and MAE of each model on the infectious curve (primary) and recovered curve."""
    rows: List[PredictionError] = []
    for name, prediction in predictions.items():
        mse_i, mae_i = _error_metrics(observed_infectious, prediction["I"])
        mse_r, mae_r = math.nan, math.nan
        if observed_recovered is not None and "R" in prediction:
            mse_r, mae_r = _error_metrics(observed_recovered, prediction["R"])
        rows.append(PredictionError(name, mse_i, mae_i, mse_r, mae_r))
    valid = [r for r in rows if math.isfinite(r.mse)]
    if not valid:
        return rows, ModelComparison("prediction_accuracy", "none", "no model produced a valid prediction")
    best = min(valid, key=lambda r: r.mse)
    ranking = " < ".join(f"{r.modelName} (MSE={r.mse:.3e})" for r in sorted(valid, key=lambda r: r.mse))
    conclusion = (
        f"{best.modelName} gives the lowest infectious-curve MSE and is preferred for this data. "
        f"Ranking by MSE: {ranking}."
    )
    return rows, ModelComparison("prediction_accuracy", best.modelName, conclusion)


def compare_latent_infectiousness(base_config: Mapping) -> List[LatentPeriodComparison]:
    """Compare SEIR outcomes with and without infectiousness during incubation."""
    rows: List[LatentPeriodComparison] = []
    for flag in (False, True):
        cfg = dict(base_config)
        cfg["infectious_during_latency"] = flag
        model = SEIRModel(cfg)
        result = model.run_simulation()
        rows.append(LatentPeriodComparison(
            withInfectiousness=flag,
            peakInfectious=float(np.max(result["I"])),
            totalInfected=float(model.N - result["S"][-1]),
            basicReproductionNumber=float(model.basic_reproduction_number),
        ))
    return rows


def run_isolation_scenarios(base_config: Mapping, scenarios: Mapping[str, Mapping]) -> Dict[str, Dict[str, np.ndarray]]:
    """Solve the seven-state isolation model for each scenario (overrides on the base config)."""
    curves: Dict[str, Dict[str, np.ndarray]] = {}
    for label, overrides in scenarios.items():
        cfg = dict(base_config)
        cfg.update(overrides)
        model = IsolationSEIRModel(cfg)
        model.solve_ode()
        curves[label] = {
            "time": model.time, "S": model.S, "E": model.E, "I": model.I,
            "Sq": model.Sq, "Eq": model.Eq, "H": model.H, "R": model.R,
        }
    return curves


def isolation_metrics(curves: Mapping[str, np.ndarray]) -> Dict[str, float]:
    """Peak infectious, peak hospitalised, final recovered and total ever isolated."""
    return {
        "peak_infectious": float(np.max(curves["I"])),
        "peak_day": float(curves["time"][int(np.argmax(curves["I"]))]),
        "peak_hospitalised": float(np.max(curves["H"])),
        "final_recovered": float(curves["R"][-1]),
        "isolated_at_end": float(curves["Sq"][-1] + curves["Eq"][-1]),
    }


def run_spatial_strategies(
    base_config: Mapping,
    strategies: Sequence[IsolationStrategy],
    snapshot_interval: Optional[int] = None,
) -> Dict[str, dict]:
    """Run the spatial model once per isolation strategy with the same random seed.

    Returns {strategy name: {"result": simulation dict, "metrics": summary dict}}.
    """
    outputs: Dict[str, dict] = {}
    for strategy in strategies:
        cfg = dict(base_config)
        cfg.update(strategy.as_config())
        model = SpatialBrownianModel(cfg)
        result = model.run_simulation(snapshot_interval=snapshot_interval)
        outputs[strategy.name] = {
            "result": result,
            "metrics": {
                "peak_infectious": float(np.max(result["I"])),
                "peak_day": float(result["time"][int(np.argmax(result["I"]))]),
                "total_infected": float(model.num_individuals - result["S"][-1]),
                "final_recovered": float(result["R"][-1]),
                "max_isolated": float(np.max(result["isolated"])),
            },
        }
        logger.info("Spatial strategy %s: peak I = %.0f", strategy.name, outputs[strategy.name]["metrics"]["peak_infectious"])
    return outputs
