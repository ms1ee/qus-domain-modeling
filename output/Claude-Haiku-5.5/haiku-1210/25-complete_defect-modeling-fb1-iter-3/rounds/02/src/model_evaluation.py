"""Sensitivity analysis, prediction-error metrics and latent-period comparison."""

import logging
from dataclasses import dataclass

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

SENSITIVITY_VARIATIONS = (-0.2, -0.1, 0.1, 0.2)


@dataclass
class PredictionMetric:
    """Prediction error metrics of one model."""

    model: str
    mse: float
    mae: float


def _as_pair(observed, predicted):
    """Convert inputs to aligned float arrays after validation."""
    obs = np.asarray(observed, dtype=float).ravel()
    pred = np.asarray(predicted, dtype=float).ravel()
    if obs.size == 0 or obs.shape != pred.shape:
        raise ValueError("observed and predicted series must be non-empty and equal length")
    if not (np.all(np.isfinite(obs)) and np.all(np.isfinite(pred))):
        raise ValueError("series contain non-finite values")
    return obs, pred


def mean_squared_error(observed, predicted):
    """Mean squared error between two series."""
    obs, pred = _as_pair(observed, predicted)
    return float(np.mean((obs - pred) ** 2))


def mean_absolute_error(observed, predicted):
    """Mean absolute error between two series."""
    obs, pred = _as_pair(observed, predicted)
    return float(np.mean(np.abs(obs - pred)))


def evaluate_predictions(observed, predictions):
    """Compute MSE and MAE for every named prediction series.

    predictions: dict mapping model name to predicted series.
    Returns dict mapping model name to PredictionMetric.
    """
    return {name: PredictionMetric(name, mean_squared_error(observed, pred),
                                   mean_absolute_error(observed, pred))
            for name, pred in predictions.items()}


def _build_model(model_name, config):
    """Instantiate and run nothing; returns the model object."""
    if model_name == "SIR":
        return SIRModel(config)
    if model_name == "SEIR":
        return SEIRModel(config)
    raise ValueError(f"unsupported model for sensitivity analysis: {model_name}")


def _model_metrics(model):
    """Run an SIR or SEIR model and extract summary outputs."""
    out = model.run_simulation()
    infected = out["I"]
    peak_day = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[peak_day]),
        "peak_day": peak_day,
        "final_size": float(model.N - out["S"][-1]),
        "r0_basic": float(model.beta / model.gamma),
    }


def run_sensitivity_analysis(sir_config, seir_config, variations=SENSITIVITY_VARIATIONS):
    """One-at-a-time sensitivity analysis of SIR and SEIR parameters.

    Each parameter is varied by the relative amounts in `variations`. The
    elasticity of the final epidemic size is (relative change of output) /
    (relative change of parameter).
    Returns a pandas DataFrame.
    """
    rows = []
    specs = (("SIR", sir_config, ("beta", "gamma")),
             ("SEIR", seir_config, ("beta", "sigma", "gamma")))
    for model_name, base_config, params in specs:
        base_model = _build_model(model_name, dict(base_config))
        base = _model_metrics(base_model)
        rows.append({"model": model_name, "parameter": "baseline", "variation": 0.0,
                     "parameter_value": np.nan, **base, "elasticity_final_size": np.nan})
        for param in params:
            base_value = float(getattr(base_model, param))
            for variation in variations:
                cfg = dict(base_config)
                cfg[param] = base_value * (1.0 + variation)
                metrics = _model_metrics(_build_model(model_name, cfg))
                if base["final_size"] > 0:
                    rel_out = (metrics["final_size"] - base["final_size"]) / base["final_size"]
                    elasticity = rel_out / variation
                else:
                    elasticity = np.nan
                rows.append({"model": model_name, "parameter": param,
                             "variation": variation, "parameter_value": cfg[param],
                             **metrics, "elasticity_final_size": elasticity})
    return pd.DataFrame(rows)


def summarize_sensitivity(df):
    """Return report lines ranking parameters by mean absolute elasticity."""
    lines = ["Sensitivity analysis summary",
             "Metric: elasticity of final epidemic size with respect to each parameter",
             "Ranking (mean absolute elasticity over variations):"]
    varied = df[df["parameter"] != "baseline"].copy()
    varied["abs_elasticity"] = varied["elasticity_final_size"].abs()
    grouped = (varied.groupby(["model", "parameter"])["abs_elasticity"].mean()
               .sort_values(ascending=False))
    for rank, ((model_name, param), value) in enumerate(grouped.items(), start=1):
        lines.append(f"{rank}. {model_name} {param}: {value:.4f}")
    if grouped.empty:
        lines.append("no sensitivity results")
    return lines


def compare_latent_infectiousness(seir_config, latent_factor=0.5):
    """Compare SEIR runs without and with infectiousness during the incubation period.

    Returns dict: label -> metrics dict (peak_infected, peak_day, final_size).
    """
    if latent_factor < 0:
        raise ValueError("latent_factor must be non-negative")
    results = {}
    for label, factor in (("without_latent_infectiousness", 0.0),
                          ("with_latent_infectiousness", float(latent_factor))):
        cfg = dict(seir_config)
        cfg["latent_infectivity"] = factor
        model = SEIRModel(cfg)
        metrics = _model_metrics(model)
        metrics["latent_infectivity"] = factor
        results[label] = metrics
    return results
