"""Model evaluation: prediction error metrics, sensitivity analysis,
latent-period comparison and isolation-strategy comparison."""

import logging
import os

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.spatial_brownian_model import (ISOLATION_STRATEGIES,
                                           SpatialBrownianModel, strategy_config)

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")


def mean_squared_error(y_true, y_pred):
    """Mean squared error between two equally long sequences."""
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    if y_true.shape != y_pred.shape or y_true.size == 0:
        raise ValueError("inputs must be non-empty and of equal shape")
    return float(np.mean((y_true - y_pred) ** 2))


def mean_absolute_error(y_true, y_pred):
    """Mean absolute error between two equally long sequences."""
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    if y_true.shape != y_pred.shape or y_true.size == 0:
        raise ValueError("inputs must be non-empty and of equal shape")
    return float(np.mean(np.abs(y_true - y_pred)))


def r_squared(y_true, y_pred):
    """Coefficient of determination (NaN if the observations are constant)."""
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    ss_tot = float(np.sum((y_true - y_true.mean()) ** 2))
    if ss_tot == 0:
        return float("nan")
    return 1.0 - float(np.sum((y_true - y_pred) ** 2)) / ss_tot


def summarize_result(result, population):
    """Peak infected, peak day and final epidemic size of a simulation."""
    infected = np.asarray(result["I"], dtype=float)
    peak_day = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[peak_day]),
        "peak_day": peak_day,
        "final_size": float(population - result["S"][-1]),
    }


def _percent_change(new, base):
    """Percentage change of new relative to base."""
    if base == 0:
        return 0.0 if new == 0 else float("inf")
    return 100.0 * (new - base) / base


def sensitivity_analysis(seir_config, perturbation_percent=10.0):
    """One-at-a-time sensitivity of SEIR outputs to +/- perturbations.

    Returns:
        list of dict rows (the first row is the unperturbed baseline).
    """
    if perturbation_percent <= 0:
        raise ValueError("perturbation_percent must be positive")
    base_cfg = dict(seir_config)
    population = float(base_cfg["N"])
    base = summarize_result(SEIRModel(base_cfg).run_simulation(), population)
    rows = [{
        "parameter_name": "baseline",
        "perturbation_percent": 0.0,
        "parameter_value": float("nan"),
        "peak_infected": base["peak_infected"],
        "peak_day": base["peak_day"],
        "final_size": base["final_size"],
        "peak_change_percent": 0.0,
        "final_size_change_percent": 0.0,
    }]
    for name in SENSITIVITY_PARAMETERS:
        base_value = float(base_cfg[name])
        for direction in (-1.0, 1.0):
            factor = 1.0 + direction * perturbation_percent / 100.0
            cfg = dict(base_cfg)
            cfg[name] = base_value * factor
            summary = summarize_result(SEIRModel(cfg).run_simulation(), population)
            rows.append({
                "parameter_name": name,
                "perturbation_percent": direction * perturbation_percent,
                "parameter_value": base_value * factor,
                "peak_infected": summary["peak_infected"],
                "peak_day": summary["peak_day"],
                "final_size": summary["final_size"],
                "peak_change_percent": _percent_change(summary["peak_infected"],
                                                       base["peak_infected"]),
                "final_size_change_percent": _percent_change(summary["final_size"],
                                                             base["final_size"]),
            })
    return rows


def write_sensitivity_csv(rows, path):
    """Write sensitivity rows to a CSV file."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def write_sensitivity_summary(rows, path):
    """Rank parameters by the mean absolute change of the final size per 1 %."""
    perturbed = [r for r in rows if r["parameter_name"] != "baseline"]
    lines = ["Sensitivity analysis summary (SEIR model)", "",
             "Sensitivity index = mean |% change in final size| / |% perturbation|", ""]
    indices = {}
    for name in SENSITIVITY_PARAMETERS:
        subset = [r for r in perturbed if r["parameter_name"] == name]
        if not subset:
            continue
        values = [abs(r["final_size_change_percent"]) / abs(r["perturbation_percent"])
                  for r in subset]
        indices[name] = float(np.mean(values))
    for name, index in indices.items():
        lines.append(f"{name}: sensitivity index = {index:.4f}")
    if indices:
        most = max(indices, key=indices.get)
        lines.append("")
        lines.append(f"Most influential parameter on the final epidemic size: {most}")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return indices


def latent_period_comparison(seir_config):
    """Compare SEIR runs with and without infectiousness in the latent period."""
    population = float(seir_config["N"])
    rows = []
    for infectious_flag in (False, True):
        cfg = dict(seir_config)
        cfg["latent_infectiousness"] = 1.0 if infectious_flag else 0.0
        summary = summarize_result(SEIRModel(cfg).run_simulation(), population)
        rows.append({
            "infectious_in_latent_period": infectious_flag,
            "peak_infected": summary["peak_infected"],
            "peak_day": summary["peak_day"],
            "total_infected": summary["final_size"],
        })
    return rows


def write_latent_comparison(rows, path):
    """Write the latent-period comparison to a text file."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    lines = ["Latent period infectiousness comparison (SEIR model)", "",
             "infectious_in_latent_period, peak_infected, peak_day, total_infected"]
    for row in rows:
        lines.append(f"{row['infectious_in_latent_period']}, {row['peak_infected']:.1f}, "
                     f"{row['peak_day']}, {row['total_infected']:.1f}")
    if len(rows) == 2:
        delta = rows[1]["total_infected"] - rows[0]["total_infected"]
        lines.append("")
        lines.append(f"Additional total infections when exposed individuals are "
                     f"infectious: {delta:.1f}")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


def spatial_strategy_comparison(spatial_config):
    """Run the spatial model under every isolation strategy.

    Returns:
        (rows, runs): rows is a list of summary dicts; runs maps the strategy
        name to {"result": time series dict, "snapshots": per-step arrays}.
    """
    rows = []
    runs = {}
    for strategy in ISOLATION_STRATEGIES:
        cfg = dict(spatial_config)
        cfg.update(strategy_config(strategy))
        model = SpatialBrownianModel(cfg)
        result = model.run_simulation()
        summary = summarize_result(result, float(model.num_individuals))
        runs[strategy.name] = {"result": result, "snapshots": model.snapshots}
        rows.append({
            "strategy": strategy.name,
            "exposed_isolation_rate": strategy.exposed_isolation_rate,
            "infectious_isolation_rate": strategy.infectious_isolation_rate,
            "isolation_duration_days": strategy.isolation_duration_days,
            "peak_infected": summary["peak_infected"],
            "peak_day": summary["peak_day"],
            "total_infected": summary["final_size"],
            "max_isolated": float(np.max(result["isolated"])),
        })
    baseline_peak = rows[0]["peak_infected"]
    baseline_total = rows[0]["total_infected"]
    for row in rows:
        row["peak_reduction_percent"] = -_percent_change(row["peak_infected"], baseline_peak)
        row["total_reduction_percent"] = -_percent_change(row["total_infected"], baseline_total)
    return rows, runs


def write_spatial_comparison(rows, path):
    """Write the isolation-strategy comparison to CSV."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def compare_models(results, daily):
    """Compare fitted model trajectories with the observed I and R series.

    Args:
        results: dict of EstimationResult objects.
        daily: DataFrame with observed I and R columns.

    Returns:
        list of dict rows with MSE, MAE and R^2 for each model and variable.
    """
    rows = []
    for name, result in results.items():
        for variable in ("I", "R"):
            observed = daily[variable].to_numpy(dtype=float)
            predicted = result.trajectory[result.state_names.index(variable)]
            n = min(len(observed), len(predicted))
            rows.append({
                "model": name,
                "variable": variable,
                "mse": mean_squared_error(observed[:n], predicted[:n]),
                "mae": mean_absolute_error(observed[:n], predicted[:n]),
                "r_squared": r_squared(observed[:n], predicted[:n]),
            })
    return rows


def write_model_comparison(rows, path):
    """Write prediction accuracy results and return the best model name.

    The best model is the one with the smallest average MSE over variables.
    """
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    per_model = {}
    for row in rows:
        per_model.setdefault(row["model"], []).append(row["mse"])
    averages = {name: float(np.mean(values)) for name, values in per_model.items()}
    best = min(averages, key=averages.get) if averages else "none"
    lines = ["Model prediction accuracy (fitted trajectories vs. observed data)", "",
             "model, variable, MSE, MAE, R_squared"]
    for row in rows:
        lines.append(f"{row['model']}, {row['variable']}, {row['mse']:.6g}, "
                     f"{row['mae']:.6g}, {row['r_squared']:.6f}")
    lines.append("")
    for name, value in averages.items():
        lines.append(f"Average MSE of {name}: {value:.6g}")
    lines.append(f"Best model by average MSE: {best}")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return best
