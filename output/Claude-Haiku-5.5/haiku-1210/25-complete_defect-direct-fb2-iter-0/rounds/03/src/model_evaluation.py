"""Model prediction error analysis, sensitivity analysis, latent-period comparison
and spatial isolation-strategy evaluation."""

import logging
import os

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel

logger = logging.getLogger(__name__)


def compute_mse(observed, predicted):
    """Mean squared error."""
    observed = np.asarray(observed, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    return float(np.mean((observed - predicted) ** 2))


def compute_mae(observed, predicted):
    """Mean absolute error."""
    observed = np.asarray(observed, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    return float(np.mean(np.abs(observed - predicted)))


def compare_models(I_obs, predictions, path):
    """Compare predicted infected curves against observations (MSE, MAE).

    predictions: dict mapping model name to predicted array of the same length.
    Returns a DataFrame sorted by MSE and writes a text report to path.
    """
    I_obs = np.asarray(I_obs, dtype=float)
    rows = []
    for name, pred in predictions.items():
        pred = np.asarray(pred, dtype=float)
        if pred.shape != I_obs.shape:
            raise ValueError(f"prediction for {name} has an incompatible length")
        rows.append({"model": name, "MSE": compute_mse(I_obs, pred),
                     "MAE": compute_mae(I_obs, pred)})
    table = pd.DataFrame(rows).sort_values("MSE").reset_index(drop=True)
    best = table.iloc[0]["model"] if not table.empty else "none"

    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("Model comparison: predicted vs observed active infected (I)\n")
        handle.write("=" * 60 + "\n")
        handle.write(table.to_string(index=False, float_format=lambda v: f"{v:.4f}"))
        handle.write("\n\n")
        handle.write(f"Best model by MSE: {best}\n")
    return table


def _seir_metrics(config):
    """Run SEIR with config and return summary metrics."""
    model = SEIRModel(config)
    result = model.run_simulation()
    infected = result["I"]
    time = result["time"]
    peak_index = int(np.argmax(infected))
    cumulative = float(np.sum((infected[1:] + infected[:-1]) * np.diff(time)) / 2.0)
    return {
        "R0_basic": result["R0_basic"],
        "peak_I": float(infected[peak_index]),
        "peak_day": float(time[peak_index]),
        "cumulative_I": cumulative,
        "final_R": float(result["R"][-1]),
    }


def run_sensitivity_analysis(base_config, factors, csv_path, summary_path,
                             parameters=("beta", "sigma", "gamma")):
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter is multiplied by each factor. Results are saved to csv_path;
    normalised sensitivity indices for each metric are written to summary_path.
    """
    if 1.0 not in factors:
        factors = list(factors) + [1.0]
    base_values = {name: float(base_config[name]) for name in parameters}
    rows = []
    for name in parameters:
        for factor in factors:
            cfg = dict(base_config)
            cfg[name] = base_values[name] * factor
            metrics = _seir_metrics(cfg)
            rows.append({"parameter": name, "factor": factor, "value": cfg[name], **metrics})
    table = pd.DataFrame(rows)
    os.makedirs(os.path.dirname(csv_path) or ".", exist_ok=True)
    table.to_csv(csv_path, index=False, float_format="%.6g")

    metric_names = ("peak_I", "cumulative_I", "final_R")
    lo, hi = min(factors), max(factors)
    indices = {}
    for name in parameters:
        subset = table[table["parameter"] == name]
        base_row = subset[subset["factor"] == 1.0].iloc[0]
        low_row = subset[subset["factor"] == lo].iloc[0]
        high_row = subset[subset["factor"] == hi].iloc[0]
        indices[name] = {}
        for metric in metric_names:
            y0 = float(base_row[metric])
            if abs(y0) < 1e-12:
                indices[name][metric] = float("nan")
                continue
            dy_rel = (float(high_row[metric]) - float(low_row[metric])) / y0
            dp_rel = hi - lo
            indices[name][metric] = dy_rel / dp_rel

    os.makedirs(os.path.dirname(summary_path) or ".", exist_ok=True)
    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write("Sensitivity analysis summary (SEIR model)\n")
        handle.write("=" * 50 + "\n")
        handle.write(f"Factors applied: {', '.join(str(f) for f in factors)}\n")
        handle.write("Normalised sensitivity index S = (dY/Y0) / (dp/p0)\n\n")
        for name in parameters:
            handle.write(f"Parameter {name}:\n")
            for metric in metric_names:
                handle.write(f"  S[{metric}] = {indices[name][metric]:.4f}\n")
        ranked = sorted(parameters, key=lambda p: -abs(indices[p]["cumulative_I"])
                        if np.isfinite(indices[p]["cumulative_I"]) else 0.0)
        handle.write("\nMost influential parameter on cumulative infections: "
                     f"{ranked[0]}\n")
    return table


def run_latent_period_comparison(base_config, path):
    """Compare SEIR models with and without infectiousness during the latent period."""
    scenarios = [
        ("PRD parameters", float(base_config["beta"])),
        ("high transmission (beta=0.3)", 0.3),
    ]
    rows = []
    for scenario, beta in scenarios:
        for epsilon, label in ((0.0, "latent non-infectious"), (1.0, "latent infectious")):
            cfg = dict(base_config)
            cfg["beta"] = beta
            cfg["exposed_infectiousness"] = epsilon
            metrics = _seir_metrics(cfg)
            rows.append({"scenario": scenario, "variant": label, **metrics})

    table = pd.DataFrame(rows)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("Infectiousness during the incubation period: comparison\n")
        handle.write("=" * 60 + "\n")
        handle.write(table.to_string(index=False, float_format=lambda v: f"{v:.4f}"))
        handle.write("\n")
    return table


def evaluate_spatial_strategies(base_config, strategies, path, replicates=3):
    """Run the spatial model for several isolation strategies and measure inhibition.

    strategies: dict name -> (v1, v2). The first entry is the reference (no isolation).
    Returns a DataFrame and writes it to path.
    """
    rows = []
    for name, (v1, v2) in strategies.items():
        totals, peaks, isolated_means = [], [], []
        for rep in range(replicates):
            cfg = dict(base_config)
            cfg.update(v1=v1, v2=v2, seed=int(base_config["seed"]) + rep)
            result = SpatialBrownianModel(cfg).run_simulation()
            n = int(cfg["num_individuals"])
            totals.append(n - result["S"][-1])
            peaks.append(float(np.max(result["I"])))
            isolated_means.append(float(np.mean(result["isolated"])))
        rows.append({
            "strategy": name,
            "v1": v1,
            "v2": v2,
            "total_infected_mean": float(np.mean(totals)),
            "peak_infected_mean": float(np.mean(peaks)),
            "mean_isolated": float(np.mean(isolated_means)),
        })
    table = pd.DataFrame(rows)
    reference = table.iloc[0]["total_infected_mean"]
    if reference > 0:
        table["inhibition_rate"] = 1.0 - table["total_infected_mean"] / reference
    else:
        table["inhibition_rate"] = np.nan

    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("Spatial Brownian model: isolation strategy comparison\n")
        handle.write(f"(averaged over {replicates} replicates; reference = first row)\n")
        handle.write("=" * 60 + "\n")
        handle.write(table.to_string(index=False, float_format=lambda v: f"{v:.4f}"))
        handle.write("\n")
    return table
