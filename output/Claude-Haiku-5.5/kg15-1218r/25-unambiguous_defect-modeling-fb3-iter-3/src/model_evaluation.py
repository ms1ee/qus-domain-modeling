"""Model evaluation: prediction errors, sensitivity analysis and latent-period study."""

import logging
import math
import os

import numpy as np
import pandas as pd

from models.numerics import merge_config
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel

LOGGER = logging.getLogger("model_evaluation")
REL_SPAN = 0.2  # relative span between the -10% and +10% perturbations


class PredictionErrorRecord:
    """Mean squared and mean absolute error of one model."""

    def __init__(self, model_name, mse, mae):
        self.model_name = model_name
        self.mse = float(mse)
        self.mae = float(mae)


def compute_prediction_error(model_name, observed, predicted):
    """Compute MSE and MAE between observed and predicted series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted series must have the same length")
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not np.any(mask):
        raise ValueError(f"no finite observation/prediction pairs for {model_name}")
    diff = pred[mask] - obs[mask]
    return PredictionErrorRecord(model_name, np.mean(diff ** 2), np.mean(np.abs(diff)))


def compare_predictions(observed, predictions):
    """Compute prediction errors for every model in ``predictions`` (name -> series)."""
    return [compute_prediction_error(name, observed, series)
            for name, series in predictions.items()]


def write_model_comparison(path, errors, target_name):
    """Write the model comparison table and return the best model (lowest MSE)."""
    if not errors:
        raise ValueError("no prediction errors to compare")
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    best = min(errors, key=lambda e: e.mse)
    lines = [f"Model prediction comparison (target: {target_name})", "=" * 60,
             f"{'model':<24}{'MSE':>20}{'MAE':>20}"]
    for err in errors:
        lines.append(f"{err.model_name:<24}{err.mse:>20.4f}{err.mae:>20.4f}")
    lines += ["", f"Best model by MSE: {best.model_name}"]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return best


def summarize_epidemic(result, infected_key="I"):
    """Peak infected count, peak day, final recovered size and R0 of a run."""
    infected = np.asarray(result[infected_key], dtype=float)
    time = np.asarray(result["time"])
    peak_idx = int(np.argmax(infected))
    return {
        "peak_I": float(infected[peak_idx]),
        "peak_day": int(time[peak_idx]),
        "final_size": float(np.asarray(result["R"])[-1]),
        "R0": float(result.get("R0_basic", math.nan)),
    }


def _write_csv(df, path):
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    df.to_csv(path, index=False)
    return path


def run_sensitivity_analysis(base_config, output_csv,
                             parameters=("beta", "sigma", "gamma", "r"),
                             perturbations=(-0.2, -0.1, 0.0, 0.1, 0.2)):
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter is multiplied by (1 + p) for every perturbation p. Results are
    written to ``output_csv``. Returns (DataFrame, indices) where indices maps each
    parameter to its normalised sensitivity index for the peak infected count and
    for the final epidemic size (central difference over +/-10%).
    """
    base = merge_config(SEIR_DEFAULTS, base_config)
    rows = []
    for name in parameters:
        if name not in base:
            raise ValueError(f"unknown SEIR parameter for sensitivity: {name}")
        base_value = float(base[name])
        for perturbation in perturbations:
            cfg = dict(base)
            cfg[name] = base_value * (1.0 + perturbation)
            try:
                summary = summarize_epidemic(SEIRModel(cfg).run_simulation())
            except ValueError as exc:
                LOGGER.warning("sensitivity case %s %+.2f skipped: %s",
                               name, perturbation, exc)
                continue
            rows.append({"parameter": name, "perturbation": perturbation,
                         "value": cfg[name], **summary})
    df = pd.DataFrame(rows)
    _write_csv(df, output_csv)

    indices = {}
    for name in parameters:
        indices[name] = {
            "peak_I": _relative_index(df, name, "peak_I"),
            "final_size": _relative_index(df, name, "final_size"),
        }
    return df, indices


def _relative_index(df, name, column):
    """Normalised sensitivity (dY/Y) / (dp/p) by central difference."""
    sub = df[df["parameter"] == name]

    def value_at(p):
        hit = sub[np.isclose(sub["perturbation"].astype(float), p)]
        return float(hit[column].iloc[0]) if len(hit) else math.nan

    y_plus, y_minus, y_base = value_at(0.1), value_at(-0.1), value_at(0.0)
    if not all(math.isfinite(v) for v in (y_plus, y_minus, y_base)) or y_base == 0:
        return math.nan
    return ((y_plus - y_minus) / y_base) / REL_SPAN


def write_sensitivity_summary(path, df, indices):
    """Write a readable summary of the sensitivity analysis."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    lines = ["Sensitivity analysis summary (SEIR model)", "=" * 60,
             "Normalised sensitivity index S = (dY/Y) / (dp/p) by central difference.",
             "|S| > 1 means the output responds more than proportionally.", ""]
    lines.append(f"{'parameter':<12}{'S(peak_I)':>16}{'S(final_size)':>18}")
    ranked = sorted(indices.items(),
                    key=lambda kv: -abs(kv[1]["peak_I"]) if math.isfinite(kv[1]["peak_I"]) else 0)
    for name, idx in ranked:
        lines.append(f"{name:<12}{idx['peak_I']:>16.4f}{idx['final_size']:>18.4f}")
    if len(df):
        lines += ["", "Most influential parameter on peak infected count: "
                  f"{ranked[0][0]}"]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


def compare_latent_infectivity(base_config, latent_infectivity=0.5):
    """Compare SEIR runs without and with infectiousness during incubation.

    Returns a list of dicts (label, latent_infectivity, peak_I, peak_day,
    final_size, R0).
    """
    if latent_infectivity < 0:
        raise ValueError("latent_infectivity must be non-negative")
    cases = [("without_latent_infectiousness", 0.0),
             ("with_latent_infectiousness", float(latent_infectivity))]
    rows = []
    for label, eps in cases:
        cfg = merge_config(SEIR_DEFAULTS, base_config)
        cfg["latent_infectivity"] = eps
        summary = summarize_epidemic(SEIRModel(cfg).run_simulation())
        rows.append({"label": label, "latent_infectivity": eps, **summary})
    return rows


def write_latent_comparison(path, rows):
    """Write the latent-period (incubation infectiousness) comparison."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    lines = ["Latent-period infectiousness comparison (SEIR model)", "=" * 60,
             f"{'scenario':<32}{'eps':>6}{'peak_I':>14}{'peak_day':>10}"
             f"{'final_size':>14}{'R0':>8}"]
    for row in rows:
        lines.append(f"{row['label']:<32}{row['latent_infectivity']:>6.2f}"
                     f"{row['peak_I']:>14.1f}{row['peak_day']:>10d}"
                     f"{row['final_size']:>14.1f}{row['R0']:>8.2f}")
    if len(rows) == 2:
        base, latent = rows
        lines += ["",
                  f"Peak infected change: {latent['peak_I'] - base['peak_I']:+.1f}",
                  f"Final size change: {latent['final_size'] - base['final_size']:+.1f}",
                  f"Peak day shift: {latent['peak_day'] - base['peak_day']:+d}"]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path
