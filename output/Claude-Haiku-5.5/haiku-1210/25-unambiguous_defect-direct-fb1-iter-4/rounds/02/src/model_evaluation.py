"""Prediction accuracy, parameter sensitivity and latent-period comparison."""

import math

import numpy as np
import pandas as pd

from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel
from parameter_estimation import (fit_seir, fit_si, fit_sir,
                                  initial_infected_count,
                                  initial_recovered_count, simulate_seir,
                                  simulate_si, simulate_sir)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")


# ----------------------------------------------------------------- metrics
def mse(a, b):
    """Mean squared error."""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    return float(np.mean((a - b) ** 2))


def mae(a, b):
    """Mean absolute error."""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    return float(np.mean(np.abs(a - b)))


def _window_metrics(obs, pred, start, stop):
    if pred is None:
        return {"mse": math.nan, "mae": math.nan}
    return {"mse": mse(pred[start:stop], obs[start:stop]),
            "mae": mae(pred[start:stop], obs[start:stop])}


def _model_metrics(I_obs, R_obs, pred_I, pred_R, split):
    """Train (in-sample) and test (out-of-sample) MSE/MAE for I and R."""
    total = I_obs.size
    entry = {}
    for label, obs, pred in (("I", I_obs, pred_I), ("R", R_obs, pred_R)):
        for period, (start, stop) in (("train", (0, split)), ("test", (split, total))):
            metrics = _window_metrics(obs, pred, start, stop)
            entry[f"{period}_mse_{label}"] = metrics["mse"]
            entry[f"{period}_mae_{label}"] = metrics["mae"]
    return entry


def evaluate_prediction_models(I_obs, R_obs, E_obs, N, train_fraction=0.7):
    """Fit each model on the first part of the data and evaluate on the rest.

    Returns a dict mapping model name to its metrics (or an "error" entry).
    """
    I_obs = np.asarray(I_obs, dtype=float)
    R_obs = np.asarray(R_obs, dtype=float)
    E_obs = np.asarray(E_obs, dtype=float)
    total = I_obs.size
    split = int(round(total * train_fraction))
    split = min(max(split, 4), total - 2)
    days = total - 1
    I0 = initial_infected_count(I_obs)
    R0 = initial_recovered_count(R_obs)
    E0 = max(float(E_obs[0]), 0.0)
    comparison = {}

    try:
        params = fit_si(I_obs[:split], N)
        pred_I = simulate_si(params, N, I0, days)
        comparison["SI"] = _model_metrics(I_obs, R_obs, pred_I, None, split)
    except (RuntimeError, ValueError) as exc:
        comparison["SI"] = {"error": str(exc)}

    try:
        params = fit_sir(I_obs[:split], R_obs[:split], N)
        pred_I, pred_R = simulate_sir(params, N, I0, R0, days)
        comparison["SIR"] = _model_metrics(I_obs, R_obs, pred_I, pred_R, split)
    except (RuntimeError, ValueError) as exc:
        comparison["SIR"] = {"error": str(exc)}

    try:
        params = fit_seir(I_obs[:split], R_obs[:split], N, E_obs[:split])
        _, pred_I, pred_R = simulate_seir(params, N, E0, I0, R0, days)
        comparison["SEIR"] = _model_metrics(I_obs, R_obs, pred_I, pred_R, split)
    except (RuntimeError, ValueError) as exc:
        comparison["SEIR"] = {"error": str(exc)}

    comparison["_split_index"] = split
    return comparison


def _best_model(comparison):
    candidates = {name: m["test_mse_I"] for name, m in comparison.items()
                  if not name.startswith("_") and "error" not in m
                  and not math.isnan(m["test_mse_I"])}
    if not candidates:
        return None
    return min(candidates, key=candidates.get)


def write_model_comparison(comparison, path):
    """Write prediction-error metrics for each model to a text file."""
    split = comparison.get("_split_index")
    lines = [
        "Model prediction accuracy comparison",
        "=" * 40,
        f"Training window: days 0 to {split - 1 if split else 'n/a'}; "
        "test window: remaining days.",
        "Metrics: MSE and MAE on infectious (I) and removed (R) counts.",
        "",
    ]
    for name in ("SI", "SIR", "SEIR"):
        entry = comparison.get(name, {})
        lines.append(f"[{name}]")
        if "error" in entry:
            lines.append(f"  status: failed ({entry['error']})")
        else:
            for key in ("train_mse_I", "train_mae_I", "test_mse_I", "test_mae_I",
                        "train_mse_R", "train_mae_R", "test_mse_R", "test_mae_R"):
                lines.append(f"  {key} = {entry[key]:.6g}")
        lines.append("")
    best = _best_model(comparison)
    lines.append(f"Conclusion: best out-of-sample fit for I(t) (lowest test MSE): "
                 f"{best if best else 'undetermined'}")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


# -------------------------------------------------------------- sensitivity
def _seir_metrics(config):
    result = SEIRModel(config).run_simulation()
    infected = result["I"]
    peak_index = int(np.argmax(infected))
    return {
        "R0_basic": result["R0_basic"],
        "peak_infected": float(infected[peak_index]),
        "peak_day": peak_index,
        "final_recovered": float(result["R"][-1]),
    }


def sensitivity_analysis(base_config=None, relative_changes=(-0.2, -0.1, 0.1, 0.2)):
    """One-at-a-time sensitivity of the SEIR outcomes to beta, sigma, gamma and r."""
    base = dict(SEIR_DEFAULTS)
    base.update(base_config or {})
    changes = sorted(set([0.0] + [float(c) for c in relative_changes]))
    rows = []
    for param in SENSITIVITY_PARAMETERS:
        for change in changes:
            cfg = dict(base)
            cfg[param] = base[param] * (1.0 + change)
            metrics = _seir_metrics(cfg)
            rows.append({"parameter": param, "relative_change": change,
                         "value": cfg[param], **metrics})
    return pd.DataFrame(rows)


def sensitivity_elasticities(df):
    """Central-difference elasticities (+/-10 %) of peak and final size."""
    result = {}
    for param, group in df.groupby("parameter", sort=False):
        base_rows = group[np.isclose(group["relative_change"], 0.0)]
        low = group[np.isclose(group["relative_change"], -0.1)]
        high = group[np.isclose(group["relative_change"], 0.1)]
        if base_rows.empty or low.empty or high.empty:
            continue
        base_row = base_rows.iloc[0]
        span = float(high["relative_change"].iloc[0] - low["relative_change"].iloc[0])
        entry = {}
        for metric in ("peak_infected", "final_recovered"):
            f0 = float(base_row[metric])
            delta = float(high[metric].iloc[0] - low[metric].iloc[0])
            entry[metric] = delta / (f0 * span) if f0 != 0 else math.nan
        result[param] = entry
    return result


def write_sensitivity_outputs(df, csv_path, summary_path):
    """Write the sensitivity CSV and a text summary; return elasticities."""
    df.to_csv(csv_path, index=False, float_format="%.6g")
    elasticities = sensitivity_elasticities(df)
    lines = [
        "Sensitivity analysis summary (SEIR model)",
        "=" * 40,
        "Elasticity = relative change of output per relative change of parameter",
        "(central difference, +/-10 %).",
        "",
    ]
    for param, values in elasticities.items():
        lines.append(f"{param}: peak_infected elasticity = {values['peak_infected']:.4f}, "
                     f"final_recovered elasticity = {values['final_recovered']:.4f}")
    if elasticities:
        most = max(elasticities, key=lambda p: abs(elasticities[p]["peak_infected"])
                   if not math.isnan(elasticities[p]["peak_infected"]) else -1)
        lines.append("")
        lines.append(f"Most influential parameter on peak infection: {most}")
    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return elasticities


# ------------------------------------------------------- latent-period study
def latent_period_comparison(base_config=None, infectiousness_levels=(0.0, 0.5, 1.0)):
    """Compare SEIR outcomes when exposed individuals are (in)fectious."""
    base = dict(SEIR_DEFAULTS)
    base.update(base_config or {})
    rows = []
    for level in infectiousness_levels:
        cfg = dict(base)
        cfg["latent_infectiousness"] = float(level)
        result = SEIRModel(cfg).run_simulation()
        infected = result["I"]
        peak_index = int(np.argmax(infected))
        rows.append({
            "latent_infectiousness": float(level),
            "R0_basic": result["R0_basic"],
            "peak_infected": float(infected[peak_index]),
            "peak_day": peak_index,
            "final_recovered": float(result["R"][-1]),
            "total_ever_infected": float(result["R"][-1] + result["I"][-1] + result["E"][-1]),
        })
    return rows


def write_latent_comparison(rows, path):
    """Write the latent-period comparison table to a text file."""
    lines = [
        "Latent-period infectiousness comparison (SEIR model)",
        "=" * 52,
        "latent_infectiousness = relative infectiousness of exposed individuals",
        "(0.0 = models without incubation-period transmission).",
        "",
    ]
    header = ("latent_infectiousness", "R0_basic", "peak_infected", "peak_day",
              "final_recovered", "total_ever_infected")
    lines.append("  ".join(f"{h:>22}" for h in header))
    for row in rows:
        lines.append("  ".join(f"{row[h]:>22.6g}" for h in header))
    if len(rows) >= 2:
        base, other = rows[0], rows[-1]
        if base["peak_infected"] > 0:
            change = (other["peak_infected"] - base["peak_infected"]) / base["peak_infected"]
            lines.append("")
            lines.append(f"Peak infection change (last vs first scenario): {change:+.2%}")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path
