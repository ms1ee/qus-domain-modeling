"""Prediction error metrics, model comparison, sensitivity and latent-period studies."""

import logging

import numpy as np
import pandas as pd

from config import ensure_parent_dir
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")
SENSITIVITY_FACTORS = (0.5, 0.8, 1.0, 1.2, 1.5)
LATENT_WEIGHTS = (0.0, 0.5, 1.0)


def _paired(observed, predicted):
    """Return validated float arrays of equal shape."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape or obs.size == 0:
        raise ValueError("observed and predicted series must have the same non-zero length")
    if not (np.all(np.isfinite(obs)) and np.all(np.isfinite(pred))):
        raise ValueError("series contain non-finite values")
    return obs, pred


def mse(observed, predicted):
    """Mean squared error."""
    obs, pred = _paired(observed, predicted)
    return float(np.mean((obs - pred) ** 2))


def mae(observed, predicted):
    """Mean absolute error."""
    obs, pred = _paired(observed, predicted)
    return float(np.mean(np.abs(obs - pred)))


def _peak(series):
    arr = np.asarray(series, dtype=float)
    idx = int(np.argmax(arr))
    return float(arr[idx]), idx


def compare_models(observed_I, observed_R, fits):
    """Compute MSE and MAE of each fitted model plus a mean baseline.

    Parameters
    ----------
    fits : list of dict
        Results from parameter_estimation (keys: model, fitted_I, fitted_R).

    Returns
    -------
    list of dict
        One row per model with MSE_I, MAE_I, MSE_R, MAE_R.
    """
    obs_i = np.asarray(observed_I, dtype=float)
    obs_r = np.asarray(observed_R, dtype=float)
    candidates = [(f["model"], f["fitted_I"], f["fitted_R"]) for f in fits]
    candidates.append(
        (
            "Baseline (mean)",
            np.full(obs_i.size, float(np.mean(obs_i))),
            np.full(obs_r.size, float(np.mean(obs_r))),
        )
    )
    rows = []
    for name, pred_i, pred_r in candidates:
        rows.append(
            {
                "model": name,
                "MSE_I": mse(obs_i, pred_i),
                "MAE_I": mae(obs_i, pred_i),
                "MSE_R": mse(obs_r, pred_r),
                "MAE_R": mae(obs_r, pred_r),
            }
        )
    return rows


def best_model_name(rows, key="MSE_I"):
    """Return the model name with the smallest value of ``key``."""
    return min(rows, key=lambda row: row[key])["model"]


def write_model_comparison(path, rows):
    """Write the model comparison table and conclusion to a text file."""
    ensure_parent_dir(path)
    header = f"{'Model':<20}{'MSE_I':>18}{'MAE_I':>18}{'MSE_R':>18}{'MAE_R':>18}"
    lines = [
        "Model comparison (prediction error on Hubei data, in-sample)",
        "=" * len(header),
        header,
    ]
    for row in rows:
        lines.append(
            f"{row['model']:<20}{row['MSE_I']:>18.4f}{row['MAE_I']:>18.4f}"
            f"{row['MSE_R']:>18.4f}{row['MAE_R']:>18.4f}"
        )
    best = best_model_name(rows)
    lines.append("")
    lines.append(f"Best model by MSE of infectious cases: {best}")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return path


def _seir_metrics(config):
    sim = SEIRModel(config).run_simulation()
    peak, peak_day = _peak(sim["I"])
    return {
        "R0": sim["R0_basic"],
        "peak_infected": peak,
        "peak_day": peak_day,
        "final_recovered": float(sim["R"][-1]),
        "final_susceptible": float(sim["S"][-1]),
    }


def sensitivity_analysis(base_config=None, factors=SENSITIVITY_FACTORS):
    """Vary each SEIR parameter by the given factors and record outcome changes.

    The sensitivity index is the relative change of the peak number of infected
    divided by the relative parameter change.

    Returns
    -------
    list of dict
        One row per (parameter, factor).
    """
    base = dict(SEIR_DEFAULTS)
    base.update(base_config or {})
    base_metrics = _seir_metrics(base)
    base_peak = base_metrics["peak_infected"]
    rows = []
    for name in SENSITIVITY_PARAMETERS:
        base_value = float(base[name])
        for factor in factors:
            cfg = dict(base)
            value = base_value * factor
            cfg[name] = value
            metrics = _seir_metrics(cfg)
            if factor == 1.0 or base_value == 0 or base_peak == 0:
                index = 0.0
            else:
                rel_change = (metrics["peak_infected"] - base_peak) / base_peak
                index = rel_change / (factor - 1.0)
            rows.append(
                {
                    "parameter": name,
                    "factor": factor,
                    "value": value,
                    **metrics,
                    "sensitivity_index": index,
                }
            )
    return rows


def write_sensitivity_csv(path, rows):
    """Write sensitivity rows to CSV."""
    ensure_parent_dir(path)
    pd.DataFrame(rows).to_csv(path, index=False, float_format="%.6f")
    return path


def write_sensitivity_summary(path, rows):
    """Rank parameters by mean absolute sensitivity index and write a summary.

    Returns
    -------
    list[str]
        The summary lines (also written to ``path``).
    """
    grouped = {}
    for row in rows:
        grouped.setdefault(row["parameter"], []).append(abs(row["sensitivity_index"]))
    ranking = sorted(
        ((float(np.mean(v)), k) for k, v in grouped.items()), reverse=True
    )
    lines = ["Sensitivity analysis summary (SEIR, peak infected)", "=" * 50]
    for rank, (score, name) in enumerate(ranking, start=1):
        lines.append(f"{rank}. {name}: mean |sensitivity index| = {score:.4f}")
    if ranking:
        lines.append(f"Most influential parameter: {ranking[0][1]}")
    ensure_parent_dir(path)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return lines


def latent_period_comparison(base_config=None, weights=LATENT_WEIGHTS):
    """Compare SEIR outcomes with and without infectiousness in the latent period.

    ``weights`` gives the relative infectiousness c of exposed individuals;
    c = 0 means no transmission during the incubation period.
    """
    base = dict(SEIR_DEFAULTS)
    base.update(base_config or {})
    rows = []
    for weight in weights:
        cfg = dict(base)
        cfg["latent_infectiousness"] = float(weight)
        sim = SEIRModel(cfg).run_simulation()
        peak, peak_day = _peak(sim["I"])
        rows.append(
            {
                "latent_infectiousness": float(weight),
                "infectious_during_latent": "yes" if weight > 0 else "no",
                "R0": sim["R0_basic"],
                "peak_infected": peak,
                "peak_day": peak_day,
                "final_recovered": float(sim["R"][-1]),
            }
        )
    base_peak = rows[0]["peak_infected"] if rows else 0.0
    for row in rows:
        if base_peak > 0:
            row["peak_change_vs_no_latent_pct"] = 100.0 * (
                row["peak_infected"] - base_peak
            ) / base_peak
        else:
            row["peak_change_vs_no_latent_pct"] = 0.0
    return rows


def write_latent_comparison(path, rows):
    """Write the latent-period comparison table to a text file."""
    ensure_parent_dir(path)
    header = (
        f"{'c':>6}{'latent_inf':>12}{'R0':>10}{'peak_I':>14}"
        f"{'peak_day':>10}{'final_R':>14}{'peak_chg_%':>12}"
    )
    lines = ["Latent-period infectiousness comparison (SEIR)", "=" * len(header), header]
    for row in rows:
        lines.append(
            f"{row['latent_infectiousness']:>6.2f}{row['infectious_during_latent']:>12}"
            f"{row['R0']:>10.3f}{row['peak_infected']:>14.2f}{row['peak_day']:>10d}"
            f"{row['final_recovered']:>14.2f}{row['peak_change_vs_no_latent_pct']:>12.2f}"
        )
    lines.append("")
    lines.append("c = relative infectiousness of exposed individuals (0 = not infectious).")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return path
