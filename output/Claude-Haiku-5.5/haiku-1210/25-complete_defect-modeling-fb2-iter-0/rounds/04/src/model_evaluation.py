"""Prediction error, parameter sensitivity and latent-period analyses."""

import os
from dataclasses import dataclass

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from validation import check_positive, check_positive_int

PARAMETER_NAMES = ("beta", "sigma", "gamma")
METRIC_NAMES = ("peak_infectious", "final_size")


@dataclass
class PredictionError:
    """Mean squared error and mean absolute error of a prediction."""

    mse: float
    mae: float


def compute_prediction_error(observed, predicted):
    """Compute MSE and MAE between observed and predicted series.

    Raises:
        ValueError: If the shapes differ, the series are empty, or they
            contain non-finite values.
    """
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: {obs.shape} vs {pred.shape}")
    if obs.size == 0:
        raise ValueError("cannot compute errors of empty series")
    if not (np.all(np.isfinite(obs)) and np.all(np.isfinite(pred))):
        raise ValueError("series contain non-finite values")
    diff = pred - obs
    return PredictionError(mse=float(np.mean(diff ** 2)),
                           mae=float(np.mean(np.abs(diff))))


def compare_models(observed_i, observed_r, predictions):
    """Compare prediction accuracy of several models.

    Args:
        observed_i: Observed infectious series.
        observed_r: Observed recovered series.
        predictions: Mapping model name -> {"I": array, "R": array or None}.

    Returns:
        list[dict]: Rows with keys model, variable, mse, mae.
    """
    rows = []
    for name, series in predictions.items():
        error_i = compute_prediction_error(observed_i, series["I"])
        rows.append({"model": name, "variable": "I",
                     "mse": error_i.mse, "mae": error_i.mae})
        if series.get("R") is not None:
            error_r = compute_prediction_error(observed_r, series["R"])
            rows.append({"model": name, "variable": "R",
                         "mse": error_r.mse, "mae": error_r.mae})
    return rows


def write_model_comparison(path, rows, description_lines):
    """Write the model comparison table to a text file."""
    lines = ["Model comparison (prediction error)", "=" * 60]
    lines.extend(description_lines)
    lines.append("")
    lines.append(f"{'model':<10}{'variable':<10}{'MSE':>22}{'MAE':>22}")
    for row in rows:
        lines.append(f"{row['model']:<10}{row['variable']:<10}"
                     f"{row['mse']:>22.6g}{row['mae']:>22.6g}")
    _write_text(path, lines)


def run_seir_metrics(params, population, e0, i0, r0, days, dt,
                     exposed_infectiousness=0.0):
    """Run an SEIR simulation and return summary metrics.

    Returns:
        dict: peak_infectious, peak_day, final_size (final recovered),
        peak_exposed.
    """
    config = {
        "N": population,
        "beta": params["beta"],
        "sigma": params["sigma"],
        "gamma": params["gamma"],
        "E0": e0,
        "I0": i0,
        "R0": r0,
        "days": days,
        "dt": dt,
        "exposed_infectiousness": exposed_infectiousness,
    }
    result = SEIRModel(config).run_simulation()
    peak_index = int(np.argmax(result["I"]))
    return {
        "peak_infectious": float(result["I"][peak_index]),
        "peak_day": peak_index,
        "final_size": float(result["R"][-1]),
        "peak_exposed": float(result["E"].max()),
    }


def sensitivity_analysis(base_params, population, e0, i0, r0, days, dt, ratio=0.1):
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each of beta, sigma and gamma is perturbed by +/- ``ratio``. The relative
    output change and the elasticity (relative output change divided by the
    relative parameter change) are reported for two outputs.

    Returns:
        pandas.DataFrame: One row per (parameter, direction, metric).
    """
    ratio = check_positive("perturbation_ratio", ratio)
    if ratio >= 1.0:
        raise ValueError("perturbation_ratio must be smaller than 1")
    base_metrics = run_seir_metrics(base_params, population, e0, i0, r0, days, dt)
    rows = []
    for name in PARAMETER_NAMES:
        base_value = float(base_params[name])
        for direction in (-1, 1):
            perturbed_value = base_value * (1.0 + direction * ratio)
            perturbed = dict(base_params)
            perturbed[name] = perturbed_value
            metrics = run_seir_metrics(perturbed, population, e0, i0, r0, days, dt)
            for metric in METRIC_NAMES:
                base_output = base_metrics[metric]
                new_output = metrics[metric]
                if base_output != 0.0:
                    change = (new_output - base_output) / base_output
                    elasticity = change / (direction * ratio)
                else:
                    change = float("nan")
                    elasticity = float("nan")
                rows.append({
                    "parameter": name,
                    "base_value": base_value,
                    "perturbation_ratio": direction * ratio,
                    "perturbed_value": perturbed_value,
                    "metric": metric,
                    "base_output": base_output,
                    "perturbed_output": new_output,
                    "output_change": change,
                    "elasticity": elasticity,
                })
    return pd.DataFrame(rows)


def write_sensitivity_csv(frame, path):
    """Write the sensitivity table as CSV."""
    _ensure_directory(path)
    frame.to_csv(path, index=False, float_format="%.6g")


def write_sensitivity_summary(frame, path):
    """Write a text summary ranking parameters by mean absolute elasticity.

    Returns:
        str: Name of the most influential parameter (or "undetermined").
    """
    lines = ["Sensitivity analysis summary", "=" * 60,
             "Mean absolute elasticity over both outputs:"]
    ranking = {}
    for name in PARAMETER_NAMES:
        subset = frame[frame["parameter"] == name]["elasticity"].abs()
        value = float(subset.mean()) if subset.notna().any() else float("nan")
        ranking[name] = value
        lines.append(f"  {name:<8}{value:>14.6g}")
    valid = {k: v for k, v in ranking.items() if np.isfinite(v)}
    most = max(valid, key=valid.get) if valid else "undetermined"
    lines.append("")
    lines.append(f"Most influential parameter: {most}")
    lines.append("Elasticity = relative change of output / relative change of parameter.")
    _write_text(path, lines)
    return most


def latent_period_comparison(base_params, population, e0, i0, r0, days, dt):
    """Compare SEIR models with and without infectiousness during incubation.

    Returns:
        list[dict]: One row per scenario with the summary metrics.
    """
    scenarios = (
        ("latent_non_infectious", 0.0),
        ("latent_infectious", 1.0),
    )
    rows = []
    for label, factor in scenarios:
        metrics = run_seir_metrics(base_params, population, e0, i0, r0, days, dt,
                                   exposed_infectiousness=factor)
        rows.append({"scenario": label, "exposed_infectiousness": factor, **metrics})
    return rows


def write_latent_period_comparison(path, rows):
    """Write the latent-period comparison to a text file."""
    lines = ["Latent (incubation) period infectiousness comparison", "=" * 60,
             f"{'scenario':<24}{'eps':>6}{'peak I':>16}{'peak day':>10}"
             f"{'peak E':>16}{'final R':>16}"]
    for row in rows:
        lines.append(f"{row['scenario']:<24}{row['exposed_infectiousness']:>6.2f}"
                     f"{row['peak_infectious']:>16.2f}{row['peak_day']:>10d}"
                     f"{row['peak_exposed']:>16.2f}{row['final_size']:>16.2f}")
    _write_text(path, lines)


def _ensure_directory(path):
    """Create the parent directory of ``path`` if necessary."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)


def _write_text(path, lines):
    """Write a list of lines to a UTF-8 text file."""
    _ensure_directory(path)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


def validate_horizon(days, dt):
    """Validate simulation horizon and step; returns (days, dt)."""
    return check_positive_int("days", days), check_positive("dt", dt)
