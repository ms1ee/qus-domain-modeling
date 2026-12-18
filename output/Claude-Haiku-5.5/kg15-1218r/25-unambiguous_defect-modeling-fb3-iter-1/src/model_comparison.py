"""Prediction-error metrics, model comparison and latent-period comparison."""

import datetime
import logging

import numpy as np
from dataclasses import dataclass

from io_utils import write_text
from models.seir_model import SEIRModel

logger = logging.getLogger(__name__)


@dataclass
class PredictionError:
    """Mean squared error and mean absolute error of a prediction."""

    mse: float
    mae: float


def compute_prediction_error(observed, predicted):
    """Compute MSE and MAE between observed and predicted series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: observed {obs.shape} vs predicted {pred.shape}")
    if obs.size == 0:
        raise ValueError("cannot compute errors on empty series")
    if not (np.all(np.isfinite(obs)) and np.all(np.isfinite(pred))):
        return PredictionError(float("nan"), float("nan"))
    diff = pred - obs
    return PredictionError(float(np.mean(diff ** 2)), float(np.mean(np.abs(diff))))


def build_comparison_rows(observed, predictions):
    """Compute error metrics for every model and every observed variable.

    Parameters
    ----------
    observed : dict
        Variable name -> observed series.
    predictions : dict
        Model name -> {variable name -> predicted series}.
    """
    rows = []
    for model_name, prediction in predictions.items():
        for variable, series in observed.items():
            if variable not in prediction:
                continue
            error = compute_prediction_error(series, prediction[variable])
            rows.append({"model": model_name, "variable": variable,
                         "mse": error.mse, "mae": error.mae})
    return rows


def write_model_comparison(rows, path):
    """Write model_comparison.txt with the MSE/MAE table and best-model conclusions."""
    lines = [
        "Model comparison (prediction error against observed daily data)",
        f"Generated: {datetime.datetime.now().isoformat(timespec='seconds')}",
        "=" * 60,
        f"{'model':<10}{'variable':<10}{'MSE':>18}{'MAE':>18}",
    ]
    for row in rows:
        lines.append(f"{row['model']:<10}{row['variable']:<10}"
                     f"{row['mse']:>18.6g}{row['mae']:>18.6g}")
    lines.append("")
    for variable in sorted({row["variable"] for row in rows}):
        candidates = [r for r in rows if r["variable"] == variable and np.isfinite(r["mse"])]
        if candidates:
            best = min(candidates, key=lambda r: r["mse"])
            lines.append(f"Best model for {variable} (lowest MSE): {best['model']}")
    write_text(path, lines)
    logger.info("Model comparison written to %s", path)
    return path


def epidemic_metrics(result):
    """Summary metrics of an SEIR-type run (peak, timing, final size)."""
    infectious = np.asarray(result["I"], dtype=float)
    susceptible = np.asarray(result["S"], dtype=float)
    return {
        "peak_infectious": float(np.max(infectious)),
        "peak_day": int(np.argmax(infectious)),
        "final_recovered": float(result["R"][-1]),
        "final_size": float(susceptible[0] - susceptible[-1]),
    }


def run_latent_period_comparison(seir_config, path):
    """Compare SEIR runs with and without infectiousness during the incubation period.

    Writes results/latent_period_comparison.txt and returns the metrics dict.
    """
    outcomes = {}
    labels = (("with_latent_infectiousness", True),
              ("without_latent_infectiousness", False))
    for label, include in labels:
        config = dict(seir_config)
        config["include_latent_infectiousness"] = include
        output = SEIRModel(config).run_simulation()
        outcomes[label] = {**epidemic_metrics(output), "R0": output["R0_basic"]}

    with_key, without_key = labels[0][0], labels[1][0]
    with_m, without_m = outcomes[with_key], outcomes[without_key]
    lines = [
        "Latent-period infectiousness comparison (SEIR)",
        "=" * 60,
    ]
    for label, _ in labels:
        m = outcomes[label]
        lines.extend([
            f"[{label}]",
            f"  basic reproduction number R0 = {m['R0']:.4f}",
            f"  peak infectious            = {m['peak_infectious']:.2f}",
            f"  day of peak                = {m['peak_day']}",
            f"  final epidemic size        = {m['final_size']:.2f}",
            "",
        ])
    lines.append("Difference (with - without):")
    lines.append(f"  peak infectious difference = "
                 f"{with_m['peak_infectious'] - without_m['peak_infectious']:.2f}")
    lines.append(f"  final size difference      = "
                 f"{with_m['final_size'] - without_m['final_size']:.2f}")
    lines.append(f"  R0 difference              = {with_m['R0'] - without_m['R0']:.4f}")
    write_text(path, lines)
    logger.info("Latent period comparison written to %s", path)
    return outcomes
