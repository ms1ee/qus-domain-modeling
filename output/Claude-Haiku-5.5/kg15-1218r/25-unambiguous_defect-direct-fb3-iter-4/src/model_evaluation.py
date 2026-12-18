"""Model evaluation: prediction errors, parameter sensitivity and latent-period study."""

import numpy as np
import pandas as pd

from config import (
    DEFAULT_SEIR_CONFIG,
    LATENT_LEVELS,
    SENSITIVITY_FACTORS,
    SENSITIVITY_PARAMETERS,
    merge_config,
)
from models.seir_model import SEIRModel


def prediction_errors(observed, predicted):
    """Compute MSE, MAE and RMSE between observed and predicted series.

    Non-finite pairs are excluded from the calculation.

    Raises:
        ValueError: if the shapes differ or no finite pairs remain.
    """
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted series must have the same shape")
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not np.any(mask):
        raise ValueError("no finite observed/predicted pairs to compare")
    error = pred[mask] - obs[mask]
    mse = float(np.mean(error ** 2))
    return {
        "MSE": mse,
        "MAE": float(np.mean(np.abs(error))),
        "RMSE": float(np.sqrt(mse)),
    }


def compare_models(observed, predictions):
    """Rank models by MSE.

    Args:
        observed: observed series.
        predictions: dict mapping model name -> predicted series.

    Returns:
        list of dicts with keys model, MSE, MAE, RMSE, rank (best first).
    """
    rows = []
    for name, predicted in predictions.items():
        errors = prediction_errors(observed, predicted)
        rows.append({"model": name, **errors})
    rows.sort(key=lambda row: row["MSE"])
    for rank, row in enumerate(rows, start=1):
        row["rank"] = rank
    return rows


def epidemic_summary(result, population):
    """Summarise an SEIR-type simulation.

    Returns:
        dict with peak_I, peak_day, final_R, total_infected (N - S at the end),
        final_size (fraction of population ever infected) and R0.
    """
    infectious = np.asarray(result["I"], dtype=float)
    peak_index = int(np.argmax(infectious))
    total_infected = float(population - result["S"][-1])
    return {
        "R0": float(result.get("R0_basic", float("nan"))),
        "peak_I": float(infectious[peak_index]),
        "peak_day": int(result["time"][peak_index]),
        "final_R": float(result["R"][-1]),
        "total_infected": total_infected,
        "final_size": total_infected / float(population),
    }


def _run_seir(config):
    """Run one SEIR simulation and return its epidemic summary."""
    model = SEIRModel(config)
    result = model.run_simulation()
    return epidemic_summary(result, model.N)


def _value_at(table, parameter, factor, metric):
    """Look up a metric for a parameter at a given factor in the sensitivity table."""
    rows = table[(table["parameter"] == parameter) & np.isclose(table["factor"], factor)]
    if rows.empty:
        return float("nan")
    return float(rows.iloc[0][metric])


def sensitivity_analysis(
    base_config=None,
    parameters=SENSITIVITY_PARAMETERS,
    factors=SENSITIVITY_FACTORS,
):
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter is multiplied by each factor while the others stay at baseline.
    Normalised sensitivity indices S = (dY / Y0) / (dp / p0) are estimated from the
    0.9 and 1.1 factors using the central difference.

    Returns:
        (pandas.DataFrame of all runs, dict of indices {param: {metric: S}}).
    """
    base = merge_config(DEFAULT_SEIR_CONFIG, base_config)
    rows = [
        {
            "parameter": "baseline",
            "factor": 1.0,
            "value": float("nan"),
            **_run_seir(base),
        }
    ]
    for parameter in parameters:
        if parameter not in base:
            raise ValueError(f"unknown sensitivity parameter '{parameter}'")
        for factor in factors:
            config = dict(base)
            config[parameter] = float(base[parameter]) * factor
            rows.append(
                {
                    "parameter": parameter,
                    "factor": factor,
                    "value": config[parameter],
                    **_run_seir(config),
                }
            )
    table = pd.DataFrame(rows)
    baseline = table[table["parameter"] == "baseline"].iloc[0]
    indices = {}
    for parameter in parameters:
        indices[parameter] = {}
        for metric in ("peak_I", "final_R"):
            y0 = float(baseline[metric])
            y_lo = _value_at(table, parameter, 0.9, metric)
            y_hi = _value_at(table, parameter, 1.1, metric)
            if y0 == 0.0 or np.isnan(y_lo) or np.isnan(y_hi):
                indices[parameter][metric] = float("nan")
            else:
                indices[parameter][metric] = ((y_hi - y_lo) / y0) / 0.2
    return table, indices


def latent_period_comparison(base_config=None, latent_levels=LATENT_LEVELS):
    """Compare SEIR epidemics with different infectiousness during the incubation period.

    latent_infectiousness = 0 means exposed individuals are not infectious; values
    above zero give exposed individuals a fraction of the infectiousness of I.

    Returns:
        pandas.DataFrame with one row per level, including differences from the
        no-infectiousness baseline.
    """
    base = merge_config(DEFAULT_SEIR_CONFIG, base_config)
    rows = []
    for level in latent_levels:
        config = dict(base)
        config["latent_infectiousness"] = float(level)
        summary = _run_seir(config)
        label = (
            "without latent infectiousness"
            if level == 0.0
            else f"with latent infectiousness ({level:.2f})"
        )
        rows.append({"latent_infectiousness": float(level), "label": label, **summary})
    table = pd.DataFrame(rows)
    reference = table.iloc[0]
    table["delta_R0"] = table["R0"] - reference["R0"]
    table["delta_peak_I"] = table["peak_I"] - reference["peak_I"]
    table["delta_final_size"] = table["final_size"] - reference["final_size"]
    return table
