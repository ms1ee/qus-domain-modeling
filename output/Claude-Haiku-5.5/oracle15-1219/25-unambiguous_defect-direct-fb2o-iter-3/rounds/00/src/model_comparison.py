"""Prediction error metrics and comparison of the fitted models."""

import logging

import numpy as np

from file_utils import write_lines

logger = logging.getLogger(__name__)


def mean_squared_error(y_true, y_pred):
    """Mean squared error between observed and predicted arrays."""
    diff = np.asarray(y_pred, dtype=float) - np.asarray(y_true, dtype=float)
    return float(np.mean(diff ** 2))


def mean_absolute_error(y_true, y_pred):
    """Mean absolute error between observed and predicted arrays."""
    diff = np.asarray(y_pred, dtype=float) - np.asarray(y_true, dtype=float)
    return float(np.mean(np.abs(diff)))


def compare_models(observed, estimates, path):
    """Compare fitted models on the observed I and R series.

    ``observed`` maps "I" and "R" to arrays; ``estimates`` is the list
    returned by the fitting functions. Writes the report to ``path`` and
    returns ``(rows, best_model)``, where best_model is the model with the
    lowest MSE on I(t) (or None).
    """
    rows = []
    for est in estimates:
        if not est:
            continue
        for var, fitted in est["fitted"].items():
            if var not in observed:
                continue
            obs = np.asarray(observed[var], dtype=float)
            pred = np.asarray(fitted, dtype=float)
            if pred.shape != obs.shape:
                logger.warning("shape mismatch for %s/%s", est["model"], var)
                continue
            rows.append({
                "model": est["model"],
                "variable": var,
                "MSE": mean_squared_error(obs, pred),
                "MAE": mean_absolute_error(obs, pred),
                "RMSE": float(np.sqrt(mean_squared_error(obs, pred))),
            })
    i_rows = [row for row in rows if row["variable"] == "I"]
    best = min(i_rows, key=lambda r: r["MSE"])["model"] if i_rows else None

    lines = ["Model prediction error comparison",
             "Predictions use the fitted parameters over the full period.", ""]
    lines.append(f"{'model':<8}{'variable':<10}{'MSE':>16}"
                 f"{'MAE':>16}{'RMSE':>16}")
    for row in rows:
        lines.append(f"{row['model']:<8}{row['variable']:<10}"
                     f"{row['MSE']:>16.4f}{row['MAE']:>16.4f}"
                     f"{row['RMSE']:>16.4f}")
    lines.append("")
    if best:
        lines.append(f"Best model by MSE on I(t): {best}")
        ranked = sorted(i_rows, key=lambda r: r["MSE"])
        lines.append("Ranking (I(t), ascending MSE): " +
                     ", ".join(r["model"] for r in ranked))
    else:
        lines.append("No I(t) predictions available for comparison.")
    write_lines(path, lines)
    return rows, best
