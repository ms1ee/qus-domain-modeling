"""Model evaluation: prediction accuracy, sensitivity, latent-period and isolation studies."""
from __future__ import annotations

import logging
import os

import numpy as np
import pandas as pd

from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import ParameterEstimator, simulate_seir
from validation import merge_config

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")


# ---------------------------------------------------------- prediction errors
def prediction_errors(observed, predicted):
    """Mean squared error and mean absolute error between two equal-length series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape or obs.size == 0:
        raise ValueError("observed and predicted series must be non-empty and equal in length")
    err = pred - obs
    return {"mse": float(np.mean(err ** 2)), "mae": float(np.mean(np.abs(err)))}


def compare_models(daily, population, train_fraction, output_path):
    """Fit SI, SIR and SEIR on the training window and score predictions on the test window."""
    obs = {key: np.asarray(daily[key], dtype=float) for key in ("E", "I", "R")}
    n = obs["I"].size
    if n < 6:
        raise ValueError("at least 6 observations are needed for a train/test comparison")
    split = int(round(n * float(train_fraction)))
    split = min(max(split, 5), n - 1)
    t = np.arange(n, dtype=float)

    estimator = ParameterEstimator(population)
    fits = [
        estimator.fit_si(t[:split], obs["I"][:split]),
        estimator.fit_sir(t[:split], obs["I"][:split], obs["R"][:split]),
        estimator.fit_seir(t[:split], obs["I"][:split], obs["R"][:split], obs["E"][:split]),
    ]

    rows = []
    nan = float("nan")
    for fit in fits:
        pred = fit["predict"](t)
        row = {
            "model": fit["model"],
            "parameters": ", ".join(f"{k}={v:.6g}" for k, v in fit["params"].items()),
            "train_points": split,
            "test_points": n - split,
        }
        for var in ("I", "R"):
            if var not in pred:
                row[f"{var}_train_mse"] = nan
                row[f"{var}_test_mse"] = nan
                row[f"{var}_test_mae"] = nan
                continue
            train = prediction_errors(obs[var][:split], pred[var][:split])
            test = prediction_errors(obs[var][split:], pred[var][split:])
            row[f"{var}_train_mse"] = train["mse"]
            row[f"{var}_test_mse"] = test["mse"]
            row[f"{var}_test_mae"] = test["mae"]
        rows.append(row)

    best = min(rows, key=lambda r: r["I_test_mse"] if np.isfinite(r["I_test_mse"]) else np.inf)
    lines = [
        "Model prediction comparison (Hubei Province COVID-19 data)",
        f"Training window: days 0-{split - 1}; test window: days {split}-{n - 1}",
        "Metrics on the active infectious series I and the removed series R.",
        "",
    ]
    for row in rows:
        lines.append(f"[{row['model']}]")
        lines.append(f"parameters: {row['parameters']}")
        for var in ("I", "R"):
            for metric in ("train_mse", "test_mse", "test_mae"):
                value = row[f"{var}_{metric}"]
                text = "n/a" if not np.isfinite(value) else f"{value:.6g}"
                lines.append(f"{var} {metric.replace('_', ' ')}: {text}")
        lines.append("")
    lines.append(f"Best model by test MSE on I: {best['model']}")
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("model comparison written to %s", output_path)
    return rows


# ------------------------------------------------------------- sensitivity
def summarize_epidemic(I, R, N):
    """Peak infectious count, its day, and final epidemic size fraction."""
    I_arr = np.asarray(I, dtype=float)
    R_arr = np.asarray(R, dtype=float)
    peak_idx = int(np.argmax(I_arr))
    return {
        "peak_infected": float(I_arr[peak_idx]),
        "peak_day": peak_idx,
        "final_size_fraction": float(R_arr[-1] / N),
    }


def run_sensitivity_analysis(base_config, factors, csv_path, summary_path):
    """Vary each SEIR parameter by the given multiplicative factors and record outcomes."""
    base_cfg = merge_config(SEIR_DEFAULTS, base_config)
    base_model = SEIRModel(base_cfg)
    base_res = base_model.run_simulation()
    N = base_model.N
    base_metrics = summarize_epidemic(base_res["I"], base_res["R"], N)

    rows = []
    for param in SENSITIVITY_PARAMETERS:
        base_value = float(base_cfg[param])
        for factor in factors:
            cfg = dict(base_cfg)
            cfg[param] = base_value * float(factor)
            try:
                res = SEIRModel(cfg).run_simulation()
            except ValueError as exc:
                logger.warning("sensitivity case %s x%s skipped: %s", param, factor, exc)
                continue
            metrics = summarize_epidemic(res["I"], res["R"], N)
            rel_peak = (metrics["peak_infected"] - base_metrics["peak_infected"]) / max(
                base_metrics["peak_infected"], 1e-12
            )
            rel_param = float(factor) - 1.0
            elasticity = rel_peak / rel_param if abs(rel_param) > 1e-12 else 0.0
            rows.append({
                "parameter": param,
                "factor": float(factor),
                "value": cfg[param],
                **metrics,
                "R0_basic": res["R0_basic"],
                "relative_change_peak": rel_peak,
                "elasticity_peak": elasticity,
            })

    df = pd.DataFrame(rows)
    os.makedirs(os.path.dirname(os.path.abspath(csv_path)), exist_ok=True)
    df.to_csv(csv_path, index=False)

    lines = [
        "Sensitivity analysis of the SEIR model",
        f"Baseline: peak infected = {base_metrics['peak_infected']:.2f} on day "
        f"{base_metrics['peak_day']}, final size = {base_metrics['final_size_fraction']:.4f}",
        "Elasticity = relative change of peak infected / relative change of parameter.",
        "",
    ]
    ranking = []
    for param in SENSITIVITY_PARAMETERS:
        subset = df[(df["parameter"] == param) & (df["factor"] != 1.0)]
        mean_abs = float(subset["elasticity_peak"].abs().mean()) if not subset.empty else 0.0
        ranking.append((mean_abs, param))
        lines.append(f"{param}: mean |elasticity| of peak infected = {mean_abs:.4f}")
    ranking.sort(reverse=True)
    lines.append("")
    lines.append(
        "Most influential parameter: " + ranking[0][1]
        + " (ordering by mean |elasticity|: " + " > ".join(p for _, p in ranking) + ")"
    )
    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("sensitivity analysis written to %s and %s", csv_path, summary_path)
    return df


# ------------------------------------------------------------ latent period
def latent_period_comparison(base_config, levels, output_path):
    """Compare SEIR epidemics with exposed individuals transmitting at different levels."""
    base_cfg = merge_config(SEIR_DEFAULTS, base_config)
    results = []
    for level in levels:
        cfg = dict(base_cfg)
        cfg["latent_infectivity"] = float(level)
        res = SEIRModel(cfg).run_simulation()
        metrics = summarize_epidemic(res["I"], res["R"], SEIRModel(cfg).N)
        results.append((level, metrics))

    baseline_peak = results[0][1]["peak_infected"]
    lines = [
        "Latent-period infectiousness comparison (SEIR model)",
        "latent_infectivity = relative infectiousness of exposed individuals (0 = not infectious)",
        "",
    ]
    for level, metrics in results:
        change = (metrics["peak_infected"] - baseline_peak) / max(baseline_peak, 1e-12)
        label = "without latent infectiousness" if level == 0 else "with latent infectiousness"
        lines.append(f"[latent_infectivity = {level}] ({label})")
        lines.append(f"peak infected: {metrics['peak_infected']:.2f}")
        lines.append(f"peak day: {metrics['peak_day']}")
        lines.append(f"final size fraction: {metrics['final_size_fraction']:.4f}")
        lines.append(f"relative change of peak vs. non-infectious latent: {change:+.4f}")
        lines.append("")
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("latent period comparison written to %s", output_path)
    return results


# --------------------------------------------------------- spatial isolation
def spatial_isolation_strategies(config):
    """Run the spatial model under several isolation strategies with a common seed."""
    base = dict(config)
    if base.get("seed") is None:
        base["seed"] = 42
    v1, v2 = float(base["v1"]), float(base["v2"])
    strategies = {
        "no isolation": {"v1": 0.0, "v2": 0.0},
        "exposed isolation only (v1)": {"v1": v1, "v2": 0.0},
        "infectious isolation only (v2)": {"v1": 0.0, "v2": v2},
        "both isolation rates (v1, v2)": {"v1": v1, "v2": v2},
    }
    outcomes = {}
    for name, overrides in strategies.items():
        cfg = dict(base)
        cfg.update(overrides)
        model = SpatialBrownianModel(cfg)
        res = model.run_simulation(record_snapshots=False)
        peak_idx = int(np.argmax(res["I"]))
        outcomes[name] = {
            "peak_infected": float(res["I"][peak_idx]),
            "peak_day": peak_idx,
            "final_recovered": float(res["R"][-1]),
            "max_isolated": float(np.max(res["isolated"])),
        }
    return outcomes
