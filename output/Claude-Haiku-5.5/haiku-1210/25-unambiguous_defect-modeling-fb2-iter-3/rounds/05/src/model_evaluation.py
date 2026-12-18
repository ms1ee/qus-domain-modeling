"""Model evaluation: prediction metrics, sensitivity analysis, latent-period
comparison and spatial isolation comparison."""

import logging
from dataclasses import dataclass

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel

LOGGER = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "r", "sigma", "gamma")
SENSITIVITY_VARIATIONS = (-0.2, -0.1, 0.1, 0.2)
ELASTICITY_STEP_PERCENT = 10.0
LATENT_INFECTIOUS_FACTOR = 0.5
SPATIAL_SEED = 2024


@dataclass
class PredictionMetric:
    """Prediction error of one model for one target series."""

    model_name: str
    target: str
    mse: float
    mae: float


def _align(observed, predicted):
    """Return finite, equal-length float arrays for comparison."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    length = min(len(obs), len(pred))
    obs, pred = obs[:length], pred[:length]
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not mask.any():
        raise ValueError("no finite overlapping values to compare")
    return obs[mask], pred[mask]


def mean_squared_error(observed, predicted):
    """Mean squared error between observed and predicted series."""
    obs, pred = _align(observed, predicted)
    return float(np.mean((obs - pred) ** 2))


def mean_absolute_error(observed, predicted):
    """Mean absolute error between observed and predicted series."""
    obs, pred = _align(observed, predicted)
    return float(np.mean(np.abs(obs - pred)))


def compute_prediction_metrics(model_name, target, observed, predicted):
    """Return a PredictionMetric with MSE and MAE."""
    return PredictionMetric(
        model_name=model_name,
        target=target,
        mse=mean_squared_error(observed, predicted),
        mae=mean_absolute_error(observed, predicted),
    )


def compare_model_predictions(observed_infected, observed_removed, results):
    """Compute MSE/MAE of every fitted model on I (and R when available).

    Parameters
    ----------
    results : dict
        Mapping model name to an EstimationResult whose ``fitted_curves``
        contain "I" and optionally "R".
    """
    metrics = []
    for name, result in results.items():
        curves = result.fitted_curves
        if "I" in curves:
            metrics.append(compute_prediction_metrics(
                name, "I", observed_infected, curves["I"]))
        if "R" in curves and observed_removed is not None:
            metrics.append(compute_prediction_metrics(
                name, "R", observed_removed, curves["R"]))
    return metrics


def scenario_metrics(time, infectious, removed=None):
    """Peak infection level and timing, plus final removed count."""
    infectious = np.asarray(infectious, dtype=float)
    time = np.asarray(time, dtype=float)
    peak_index = int(np.argmax(infectious))
    metrics = {
        "peak_infected": float(infectious[peak_index]),
        "peak_day": float(time[peak_index]),
    }
    if removed is not None:
        metrics["final_removed"] = float(np.asarray(removed)[-1])
    return metrics


def _seir_row(parameter, variation, value, output, population):
    """Build one result row from an SEIR simulation output."""
    metrics = scenario_metrics(output["time"], output["I"], output["R"])
    return {
        "parameter": parameter,
        "variation_percent": variation,
        "parameter_value": value,
        "R0_basic": output["R0_basic"],
        "peak_infected": metrics["peak_infected"],
        "peak_day": metrics["peak_day"],
        "final_recovered": metrics["final_removed"],
        "total_ever_infected": float(population - output["S"][-1]),
    }


def run_sensitivity_analysis(base_config=None,
                             parameters=SENSITIVITY_PARAMETERS,
                             variations=SENSITIVITY_VARIATIONS):
    """Vary each SEIR parameter by the given relative amounts.

    Returns a list of row dictionaries, including a baseline row.
    """
    base_model = SEIRModel(base_config)
    base_values = {
        "beta": base_model.beta,
        "r": base_model.r,
        "sigma": base_model.sigma,
        "gamma": base_model.gamma,
    }
    cfg = dict(base_config or {})
    population = base_model.N
    rows = [_seir_row("baseline", 0.0, float("nan"),
                      base_model.run_simulation(), population)]
    for name in parameters:
        if name not in base_values:
            raise ValueError(f"unsupported sensitivity parameter: {name}")
        for variation in variations:
            value = base_values[name] * (1.0 + variation)
            run_cfg = dict(cfg)
            run_cfg[name] = value
            output = SEIRModel(run_cfg).run_simulation()
            rows.append(_seir_row(name, variation * 100.0, value, output,
                                  population))
    return rows


def write_sensitivity_csv(rows, path):
    """Write the sensitivity rows to a CSV file."""
    frame = pd.DataFrame(rows)
    frame.to_csv(path, index=False, float_format="%.6g")
    return str(path)


def sensitivity_elasticities(rows, metric="peak_infected",
                             step=ELASTICITY_STEP_PERCENT):
    """Elasticity of ``metric`` with respect to each parameter.

    Estimated as ((M(+step) - M(-step)) / M0) / (2 * step / 100).
    """
    baseline = next(r for r in rows if r["parameter"] == "baseline")
    base_value = baseline[metric]
    result = {}
    for name in sorted({r["parameter"] for r in rows} - {"baseline"}):
        plus = [r for r in rows if r["parameter"] == name
                and abs(r["variation_percent"] - step) < 1e-9]
        minus = [r for r in rows if r["parameter"] == name
                 and abs(r["variation_percent"] + step) < 1e-9]
        if not plus or not minus or base_value == 0:
            result[name] = float("nan")
            continue
        delta = plus[0][metric] - minus[0][metric]
        result[name] = (delta / base_value) / (2.0 * step / 100.0)
    return result


def run_latent_period_comparison(base_config=None,
                                 infectious_factor=LATENT_INFECTIOUS_FACTOR):
    """Compare SEIR runs with and without infectiousness in the latent
    period (epsilon = 0 versus epsilon = ``infectious_factor``)."""
    cfg = dict(base_config or {})
    population = SEIRModel(cfg).N
    rows = []
    for label, epsilon in (("without_latent_infectiousness", 0.0),
                           ("with_latent_infectiousness",
                            infectious_factor)):
        output = SEIRModel({**cfg, "epsilon": epsilon}).run_simulation()
        metrics = scenario_metrics(output["time"], output["I"],
                                   output["R"])
        rows.append({
            "scenario": label,
            "epsilon": epsilon,
            "R0_basic": output["R0_basic"],
            "peak_infected": metrics["peak_infected"],
            "peak_day": metrics["peak_day"],
            "final_recovered": metrics["final_removed"],
            "total_ever_infected": float(population - output["S"][-1]),
        })
    return rows


def run_spatial_isolation_comparison(base_config=None, seed=SPATIAL_SEED):
    """Run the spatial model without and with isolation strategies.

    Returns
    -------
    dict
        ``"no_isolation"`` and ``"isolation"`` simulation results; the
        isolation run also contains position snapshots.
    """
    cfg = dict(base_config or {})
    no_iso_cfg = dict(cfg)
    no_iso_cfg.update({"v1": 0.0, "v2": 0.0, "seed": seed})
    iso_cfg = dict(cfg)
    iso_cfg.update({"seed": seed})
    no_iso = SpatialBrownianModel(no_iso_cfg).run_simulation()
    isolation = SpatialBrownianModel(iso_cfg).run_simulation(
        record_frames=True)
    return {"no_isolation": no_iso, "isolation": isolation}


def spatial_summary(result, population):
    """Peak infected count, its day, and total ever infected."""
    metrics = scenario_metrics(result["time"], result["I"])
    metrics["total_ever_infected"] = float(population - result["S"][-1])
    return metrics
