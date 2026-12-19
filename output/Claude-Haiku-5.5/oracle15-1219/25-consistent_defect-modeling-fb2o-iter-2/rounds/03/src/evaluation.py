"""Model evaluation: sensitivity analysis, prediction errors and latent-period comparison."""
from __future__ import annotations

import math
from typing import Dict, List, Sequence, Tuple

import numpy as np

from models.seir_model import SEIRModel


def compute_mse_mae(observed: Sequence[float], predicted: Sequence[float]) -> Tuple[float, float]:
    """Mean squared error and mean absolute error over finite paired values."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch between observed {obs.shape} and predicted {pred.shape}")
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not np.any(mask):
        return float("nan"), float("nan")
    diff = obs[mask] - pred[mask]
    return float(np.mean(diff ** 2)), float(np.mean(np.abs(diff)))


def summarize_run(result: dict, population: float) -> dict:
    """Peak infection, final sizes and total infections of an SEIR-type run."""
    infected = np.asarray(result["I"], dtype=float)
    time = np.asarray(result["time"], dtype=float)
    peak = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[peak]),
        "peak_day": float(time[peak]),
        "final_susceptible": float(result["S"][-1]),
        "final_recovered": float(result["R"][-1]),
        "total_infected": float(population - result["S"][-1]),
    }


def _relative_change(value: float, base: float) -> float:
    if base == 0 or not math.isfinite(base):
        return float("nan")
    return (value - base) / base


def sensitivity_analysis(base_config: dict, parameters=("beta", "sigma", "gamma", "r"),
                         variations=(-0.2, -0.1, 0.1, 0.2)) -> Tuple[List[dict], dict]:
    """One-at-a-time sensitivity analysis of the SEIR model.

    Returns (rows, base_metrics). Each row describes one parameter perturbation.
    """
    base_model = SEIRModel(base_config)
    base_metrics = summarize_run(base_model.run_simulation(), base_model.N)
    rows: List[dict] = []
    for name in parameters:
        if name not in base_config:
            raise KeyError(f"parameter '{name}' missing from base configuration")
        base_value = float(base_config[name])
        for variation in variations:
            cfg = dict(base_config)
            cfg[name] = base_value * (1.0 + variation)
            model = SEIRModel(cfg)
            metrics = summarize_run(model.run_simulation(), model.N)
            rows.append({
                "parameter": name,
                "variation_rate": variation,
                "parameter_value": cfg[name],
                "peak_infected": metrics["peak_infected"],
                "peak_day": metrics["peak_day"],
                "total_infected": metrics["total_infected"],
                "final_recovered": metrics["final_recovered"],
                "relative_change_peak": _relative_change(metrics["peak_infected"],
                                                         base_metrics["peak_infected"]),
                "relative_change_total": _relative_change(metrics["total_infected"],
                                                          base_metrics["total_infected"]),
            })
    return rows, base_metrics


def summarize_sensitivity(rows: List[dict]) -> Dict[str, float]:
    """Mean absolute relative change of total infections for each parameter."""
    grouped: Dict[str, List[float]] = {}
    for row in rows:
        value = row["relative_change_total"]
        if math.isfinite(value):
            grouped.setdefault(row["parameter"], []).append(abs(value))
    return {name: float(np.mean(values)) for name, values in grouped.items()}


def latent_period_comparison(base_config: dict) -> List[dict]:
    """Compare SEIR runs where exposed individuals are non-infectious vs infectious."""
    scenarios = [("without_latent_infectiousness", 0.0),
                 ("with_latent_infectiousness", 1.0)]
    rows = []
    for name, factor in scenarios:
        model = SEIRModel(dict(base_config, latent_infectivity=factor))
        metrics = summarize_run(model.run_simulation(), model.N)
        rows.append({
            "scenario": name,
            "latent_infectivity": factor,
            "basic_R0": model.basic_reproduction_number,
            "peak_infected": metrics["peak_infected"],
            "peak_day": metrics["peak_day"],
            "total_infected": metrics["total_infected"],
            "final_recovered": metrics["final_recovered"],
        })
    return rows


def compare_models(observed: Dict[str, Sequence[float]],
                   predictions: Dict[str, Dict[str, Sequence[float]]]) -> Tuple[List[dict], str]:
    """Compute MSE and MAE of each model's predictions against observed series.

    The primary metric is on the infected series "I" (mse/mae columns); "R" metrics are
    reported where a model predicts recovered counts. Returns (rows, best_model_name).
    """
    rows = []
    for name, prediction in predictions.items():
        row = {"model": name}
        for key in ("I", "R"):
            if key in prediction and key in observed:
                mse, mae = compute_mse_mae(observed[key], prediction[key])
            else:
                mse, mae = float("nan"), float("nan")
            row[f"{key}_mse"] = mse
            row[f"{key}_mae"] = mae
        row["mse"] = row["I_mse"]
        row["mae"] = row["I_mae"]
        rows.append(row)
    valid = [r for r in rows if math.isfinite(r["mse"])]
    best = min(valid, key=lambda r: r["mse"])["model"] if valid else "none"
    return rows, best


def summarize_spatial(result: dict) -> dict:
    """Key metrics of a spatial simulation run."""
    infected = np.asarray(result["I"], dtype=float)
    peak = int(np.argmax(infected))
    population = float(result["N"])
    return {
        "peak_infected": float(infected[peak]),
        "peak_day": float(result["time"][peak]),
        "total_infected": population - float(result["S"][-1]),
        "max_isolated": float(np.max(result["isolated"])),
        "final_recovered": float(result["R"][-1]),
    }
