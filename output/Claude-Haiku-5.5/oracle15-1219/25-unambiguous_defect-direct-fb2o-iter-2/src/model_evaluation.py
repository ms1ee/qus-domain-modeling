"""Model evaluation: error metrics, sensitivity analysis, latent-period comparison."""

import logging
import math

import numpy as np
import pandas as pd

from config import get_model_config
from models.seir_model import SEIRModel
from report import write_lines
from validation import require_non_negative

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")
SENSITIVITY_FACTORS = (0.5, 0.8, 1.0, 1.2, 1.5)


def mse_mae(observed, predicted):
    """Mean squared error and mean absolute error over finite paired values."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    n = min(len(obs), len(pred))
    obs, pred = obs[:n], pred[:n]
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not mask.any():
        raise ValueError("no finite paired values to compute error metrics")
    diff = obs[mask] - pred[mask]
    return float(np.mean(diff ** 2)), float(np.mean(np.abs(diff)))


def compare_models(real_I, predictions):
    """Compare model predictions with observed active infections.

    ``predictions`` maps model names to predicted I arrays. Returns a DataFrame
    sorted by MSE (best model first).
    """
    rows = []
    for name, pred in predictions.items():
        try:
            mse, mae = mse_mae(real_I, pred)
        except ValueError as exc:
            logger.warning("Cannot evaluate model %s: %s", name, exc)
            continue
        rows.append({"model": name, "MSE": mse, "RMSE": math.sqrt(mse), "MAE": mae})
    if not rows:
        return pd.DataFrame(columns=["model", "MSE", "RMSE", "MAE"])
    return pd.DataFrame(rows).sort_values("MSE").reset_index(drop=True)


def write_model_comparison(path, comparison):
    """Write the model comparison table and the best-model conclusion."""
    lines = [
        "Model comparison: prediction error against observed active infections (I)",
        "=" * 70,
    ]
    if comparison.empty:
        lines.append("No model predictions were available.")
    else:
        lines.append(comparison.to_string(index=False, float_format=lambda v: f"{v:.6g}"))
        best = comparison.iloc[0]
        lines.append("")
        lines.append(
            f"Conclusion: {best['model']} has the lowest MSE ({best['MSE']:.6g}) "
            f"and MAE ({best['MAE']:.6g}) among the compared models."
        )
    return write_lines(path, lines)


def summarize_seir_run(cfg):
    """Run an SEIR configuration and return headline metrics."""
    model = SEIRModel(cfg)
    result = model.run_simulation()
    I = result["I"]
    final_recovered = float(result["R"][-1])
    return {
        "R0": float(result["R0_basic"]),
        "peak_infected": float(I.max()),
        "peak_day": int(np.argmax(I)),
        "final_recovered": final_recovered,
        "attack_rate": final_recovered / model.N,
    }


def run_sensitivity_analysis(base_config=None, factors=SENSITIVITY_FACTORS):
    """Vary each SEIR parameter by the given factors and record outcome metrics."""
    base = get_model_config("seir", base_config)
    rows = []
    for param in SENSITIVITY_PARAMETERS:
        for factor in factors:
            cfg = dict(base)
            cfg[param] = float(base[param]) * float(factor)
            row = {"parameter": param, "factor": float(factor), "value": cfg[param]}
            row.update(summarize_seir_run(cfg))
            rows.append(row)
    return pd.DataFrame(rows)


def _metric_at(df, param, factor, metric):
    """Look up a metric for a parameter at the requested factor."""
    subset = df[(df["parameter"] == param) & np.isclose(df["factor"], factor)]
    if subset.empty:
        raise ValueError(f"no sensitivity row for {param} at factor {factor}")
    return float(subset.iloc[0][metric])


def summarize_sensitivity(df, low=0.8, high=1.2, base=1.0):
    """Elasticities of key metrics with respect to each parameter.

    Elasticity = [(y_high - y_low) / y_base] / [(x_high - x_low) / x_base].
    Returns a list of text lines.
    """
    lines = [
        "Sensitivity analysis summary (SEIR, one-at-a-time perturbation)",
        f"Elasticity computed from factors {low} and {high} relative to {base}.",
        "",
    ]
    ranking = []
    for param in SENSITIVITY_PARAMETERS:
        entry = {}
        for metric in ("R0", "peak_infected", "final_recovered"):
            y_low = _metric_at(df, param, low, metric)
            y_high = _metric_at(df, param, high, metric)
            y_base = _metric_at(df, param, base, metric)
            if y_base == 0:
                entry[metric] = float("nan")
            else:
                entry[metric] = ((y_high - y_low) / y_base) / ((high - low) / base)
        ranking.append((param, entry))
        lines.append(
            f"{param}: elasticity R0 = {entry['R0']:.4f}, "
            f"peak infected = {entry['peak_infected']:.4f}, "
            f"final recovered = {entry['final_recovered']:.4f}"
        )
    finite = [(p, e["peak_infected"]) for p, e in ranking if np.isfinite(e["peak_infected"])]
    if finite:
        most = max(finite, key=lambda item: abs(item[1]))[0]
        lines.append("")
        lines.append(f"Most influential parameter on peak infections: {most}.")
    return lines


def write_sensitivity_outputs(df, csv_path, summary_path):
    """Save the sensitivity table as CSV and the summary as text."""
    directory_ok = write_lines(summary_path, summarize_sensitivity(df))
    df.to_csv(csv_path, index=False, float_format="%.6g")
    logger.info("Sensitivity analysis written to %s", csv_path)
    return csv_path, directory_ok


def run_latent_period_comparison(base_config=None, levels=(0.0, 0.5, 1.0)):
    """Compare SEIR outcomes for different infectiousness levels during latency.

    level = 0 means exposed individuals are not infectious (standard model).
    """
    base = get_model_config("seir", base_config)
    rows = []
    for level in levels:
        cfg = dict(base)
        cfg["latent_infectiousness"] = float(require_non_negative("latent_infectiousness", level))
        metrics = summarize_seir_run(cfg)
        rows.append({
            "latent_infectiousness": float(level),
            "exposed_transmit": level > 0,
            **metrics,
        })
    return pd.DataFrame(rows)


def write_latent_period_comparison(path, df):
    """Write the latent-period comparison table to a text file."""
    lines = [
        "Latent-period infectiousness comparison (SEIR)",
        "=" * 70,
        "latent_infectiousness = 0 : exposed individuals are not infectious",
        "latent_infectiousness > 0: exposed individuals transmit at that relative rate",
        "",
        df.to_string(index=False, float_format=lambda v: f"{v:.6g}"),
    ]
    if len(df) >= 2:
        base_peak = float(df.iloc[0]["peak_infected"])
        other_peak = float(df.iloc[-1]["peak_infected"])
        lines.append("")
        lines.append(
            "Peak infections change when exposed individuals are infectious: "
            f"{other_peak - base_peak:+.2f} ({(other_peak - base_peak) / max(base_peak, 1e-12) * 100:+.2f}%)."
        )
    return write_lines(path, lines)
