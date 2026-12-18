"""Prediction-error metrics (MSE, RMSE, MAE) for comparing models."""

from __future__ import annotations

import logging
import math

import numpy as np

from reporting import format_table, write_text

logger = logging.getLogger(__name__)


def _paired(observed, predicted):
    """Return observed and predicted values where both are finite."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(
            f"shape mismatch between observed {obs.shape} and "
            f"predicted {pred.shape}")
    mask = np.isfinite(obs) & np.isfinite(pred)
    return obs[mask], pred[mask]


def mean_squared_error(observed, predicted):
    """Mean squared error over paired finite values."""
    obs, pred = _paired(observed, predicted)
    if obs.size == 0:
        raise ValueError("no finite pairs to compare")
    return float(np.mean((obs - pred) ** 2))


def mean_absolute_error(observed, predicted):
    """Mean absolute error over paired finite values."""
    obs, pred = _paired(observed, predicted)
    if obs.size == 0:
        raise ValueError("no finite pairs to compare")
    return float(np.mean(np.abs(obs - pred)))


def evaluate_predictions(observed, predictions):
    """Compute error metrics for each named prediction series.

    ``predictions`` maps model names to predicted arrays. Returns rows sorted
    by MSE (best first).
    """
    rows = []
    for name, predicted in predictions.items():
        try:
            mse = mean_squared_error(observed, predicted)
            mae = mean_absolute_error(observed, predicted)
        except ValueError as exc:
            logger.warning("cannot evaluate %s: %s", name, exc)
            continue
        n_points = int(np.sum(np.isfinite(np.asarray(predicted, float))))
        rows.append({"model": name, "MSE": mse, "RMSE": math.sqrt(mse),
                     "MAE": mae, "n": n_points})
    rows.sort(key=lambda row: row["MSE"])
    return rows


def write_model_comparison(rows, path, observed_label, n_points):
    """Write the comparison table and the best model to a text file."""
    lines = [
        "Model prediction accuracy comparison",
        f"Observed series: {observed_label}",
        f"Number of daily points: {n_points}",
        "Lower MSE and MAE indicate better accuracy.",
        "",
    ]
    if rows:
        lines.extend(format_table(rows, ["model", "MSE", "RMSE", "MAE", "n"]))
        lines.append("")
        lines.append(f"Best model by MSE: {rows[0]['model']}")
    else:
        lines.append("No model predictions could be evaluated.")
    return write_text(path, lines)
