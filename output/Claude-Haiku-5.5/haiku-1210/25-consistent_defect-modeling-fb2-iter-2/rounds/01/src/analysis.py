"""Sensitivity analysis, prediction metrics, latent-period and isolation comparisons (PRD 2.3, 2.5)."""
from __future__ import annotations

import copy
import logging
from dataclasses import dataclass

import numpy as np
import pandas as pd

from config import ISOLATION_SEIR_DEFAULTS, SEIR_DEFAULTS, SIR_DEFAULTS, SPATIAL_DEFAULTS
from models.isolation_seir_model import IsolationSEIRModel, no_isolation_config
from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import IsolationStrategy, SpatialBrownianModel
from report import write_lines

logger = logging.getLogger(__name__)

DEFAULT_STRATEGIES = [
    IsolationStrategy("no_isolation", 0.0, 0.0, 14),
    IsolationStrategy("exposed_only", 1.0 / 5.0, 0.0, 14),
    IsolationStrategy("infectious_only", 0.0, 1.0 / 3.0, 14),
    IsolationStrategy("full_isolation", 1.0 / 5.0, 1.0 / 3.0, 14),
    IsolationStrategy("short_duration", 1.0 / 5.0, 1.0 / 3.0, 7),
]


@dataclass
class PredictionMetric:
    """MSE and MAE of a model prediction for one variable."""

    model: str
    variable: str
    mse: float
    mae: float


def summarize_trajectory(t, infected, final_size: float) -> dict:
    """Peak infected, peak day and final size of an epidemic curve."""
    infected = np.asarray(infected, dtype=float)
    t = np.asarray(t, dtype=float)
    index = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[index]),
        "peak_day": float(t[index]),
        "final_size": float(final_size),
    }


# ------------------------------------------------------------- sensitivity
def _simulate(name: str, config: dict):
    """Run SIR or SEIR; return (result arrays, time axis, population, R0)."""
    if name == "SIR":
        model = SIRModel(config)
        res = model.run_simulation()
        t = np.arange(len(res["I"]), dtype=float)
        return res, t, model.N, model.basic_reproduction_number
    model = SEIRModel(config)
    res = model.run_simulation()
    return res, res["time"], model.N, res["R0_basic"]


def _elasticity(new_value: float, base_value: float, relative_change: float) -> float:
    """Relative output change divided by relative input change; NaN if undefined."""
    if base_value == 0 or relative_change == 0 or not np.isfinite(new_value):
        return float("nan")
    return ((new_value - base_value) / base_value) / relative_change


def run_sensitivity_analysis(perturbation_percent: float = 10.0) -> pd.DataFrame:
    """Perturb each parameter by +/- perturbation_percent and record the outputs."""
    specs = {
        "SIR": (SIR_DEFAULTS, ["beta", "gamma"]),
        "SEIR": (SEIR_DEFAULTS, ["beta", "sigma", "gamma", "r"]),
    }
    rows = []
    for name, (defaults, params) in specs.items():
        res, t, population, r0 = _simulate(name, copy.deepcopy(defaults))
        base = summarize_trajectory(t, res["I"], population - res["S"][-1] * 0 - 0)
        base["final_size"] = float(population - res["S"][-1])
        rows.append({
            "model": name, "parameter": "baseline", "perturbation_percent": 0.0,
            "parameter_value": float("nan"), "peak_infected": base["peak_infected"],
            "peak_day": base["peak_day"], "final_size": base["final_size"],
            "basic_reproduction_number": r0,
            "elasticity_peak_infected": float("nan"),
            "elasticity_final_size": float("nan"),
        })
        for param in params:
            for sign in (-1.0, 1.0):
                relative = sign * perturbation_percent / 100.0
                cfg = copy.deepcopy(defaults)
                cfg[param] = float(cfg[param]) * (1.0 + relative)
                res_p, t_p, population_p, r0_p = _simulate(name, cfg)
                stats = summarize_trajectory(t_p, res_p["I"], 0.0)
                stats["final_size"] = float(population_p - res_p["S"][-1])
                rows.append({
                    "model": name, "parameter": param,
                    "perturbation_percent": sign * perturbation_percent,
                    "parameter_value": cfg[param],
                    "peak_infected": stats["peak_infected"],
                    "peak_day": stats["peak_day"],
                    "final_size": stats["final_size"],
                    "basic_reproduction_number": r0_p,
                    "elasticity_peak_infected": _elasticity(
                        stats["peak_infected"], base["peak_infected"], relative),
                    "elasticity_final_size": _elasticity(
                        stats["final_size"], base["final_size"], relative),
                })
    return pd.DataFrame(rows)


def sensitivity_summary_lines(df: pd.DataFrame) -> list:
    """Human-readable ranking of the most influential parameter per model."""
    lines = ["Sensitivity analysis summary",
             "Elasticity = relative change of output / relative change of parameter",
             ""]
    for model, group in df[df["parameter"] != "baseline"].groupby("model"):
        ranking = (group.assign(abs_e=group["elasticity_final_size"].abs())
                   .groupby("parameter")["abs_e"].mean().sort_values(ascending=False))
        lines.append(f"{model} model (mean |elasticity| of final size):")
        for param, value in ranking.items():
            lines.append(f"  {param}: {value:.4f}")
        if len(ranking):
            lines.append(f"  most sensitive parameter: {ranking.index[0]}")
        lines.append("")
    return lines


# ----------------------------------------------------------- latent period
def compare_latent_infectiousness(factors=(0.0, 1.0), config=None) -> dict:
    """Compare SEIR runs with and without infectiousness during incubation."""
    results = {}
    for factor in factors:
        cfg = {**SEIR_DEFAULTS, **(config or {})}
        cfg["latent_infectiousness"] = float(factor)
        model = SEIRModel(cfg)
        res = model.run_simulation()
        stats = summarize_trajectory(res["time"], res["I"], model.N - res["S"][-1])
        stats["R0_basic"] = res["R0_basic"]
        stats["with_infectious_latent"] = factor > 0
        stats["latent_infectiousness"] = float(factor)
        results[f"k={factor:g}"] = stats
    return results


def write_latent_comparison(path, results: dict) -> bool:
    """Write the latent-period comparison file."""
    lines = ["Latent-period infectiousness comparison (SEIR)",
             "k = relative infectiousness of exposed individuals (0 = not infectious)",
             ""]
    for label, stats in results.items():
        lines.append(f"{label}: with infectious latent period = {stats['with_infectious_latent']}")
        lines.append(f"  peak infected = {stats['peak_infected']:.2f} at day {stats['peak_day']:.0f}")
        lines.append(f"  final size = {stats['final_size']:.2f}")
        lines.append(f"  basic reproduction number R0 = {stats['R0_basic']:.4f}")
    if len(results) >= 2:
        values = list(results.values())
        lines.append("")
        lines.append(f"Difference in peak infected (last minus first): "
                     f"{values[-1]['peak_infected'] - values[0]['peak_infected']:.2f}")
        lines.append(f"Difference in final size (last minus first): "
                     f"{values[-1]['final_size'] - values[0]['final_size']:.2f}")
    return write_lines(path, lines)


# --------------------------------------------------------- isolation models
def _isolation_arrays(model: IsolationSEIRModel) -> dict:
    return {
        "S": model.S, "E": model.E, "I": model.I, "R": model.R,
        "Sq": model.Sq, "Eq": model.Eq, "H": model.H,
        "isolated": model.Sq + model.Eq + model.H,
    }


def compare_isolation(config=None) -> dict:
    """Simulate the isolation SEIR model with and without isolation measures."""
    iso_cfg = {**ISOLATION_SEIR_DEFAULTS, **(config or {})}
    base_model = IsolationSEIRModel(no_isolation_config(iso_cfg))
    base_model.solve_ode()
    iso_model = IsolationSEIRModel(iso_cfg)
    iso_model.solve_ode()
    base = _isolation_arrays(base_model)
    iso = _isolation_arrays(iso_model)
    base_stats = summarize_trajectory(base_model.time, base["I"],
                                      base_model.N - base["S"][-1] - base["Sq"][-1])
    iso_stats = summarize_trajectory(iso_model.time, iso["I"],
                                     iso_model.N - iso["S"][-1] - iso["Sq"][-1])
    return {"time": iso_model.time, "baseline": base, "isolation": iso,
            "baseline_stats": base_stats, "isolation_stats": iso_stats}


def write_isolation_comparison(path, comparison: dict) -> bool:
    """Write the isolation comparison summary."""
    b = comparison["baseline_stats"]
    i = comparison["isolation_stats"]
    lines = ["Isolation measures comparison (seven-state SEIR model)",
             f"Without isolation: peak infected {b['peak_infected']:.2f} "
             f"(day {b['peak_day']:.0f}), final size {b['final_size']:.2f}",
             f"With isolation:    peak infected {i['peak_infected']:.2f} "
             f"(day {i['peak_day']:.0f}), final size {i['final_size']:.2f}"]
    if b["peak_infected"] > 0:
        reduction = (1 - i["peak_infected"] / b["peak_infected"]) * 100
        lines.append(f"Peak reduction: {reduction:.2f}%")
    return write_lines(path, lines)


# -------------------------------------------------------------- spatial
def spatial_stats(result: dict, population: int) -> dict:
    """Peak infected, peak day, final size and peak isolated count of a spatial run."""
    stats = summarize_trajectory(result["time"], result["I"], population - result["S"][-1])
    stats["peak_isolated"] = float(np.max(result["isolated"]))
    return stats


def compare_spatial_strategies(strategies=DEFAULT_STRATEGIES, base_config=None) -> dict:
    """Run the spatial model once per isolation strategy (same random seed)."""
    results = {}
    for strategy in strategies:
        cfg = strategy.apply_to({**SPATIAL_DEFAULTS, **(base_config or {})})
        model = SpatialBrownianModel(cfg)
        results[strategy.name] = {
            "result": model.run_simulation(),
            "population": model.num_individuals,
        }
        logger.info("spatial strategy %s finished", strategy.name)
    return results


def write_spatial_inhibition(path, results: dict) -> bool:
    """Write the spatial isolation-strategy comparison."""
    lines = ["Spatial Brownian isolation strategy comparison",
             "strategy | peak infected | peak day | final size | peak isolated", ""]
    for name, entry in results.items():
        stats = spatial_stats(entry["result"], entry["population"])
        lines.append(f"{name}: peak={stats['peak_infected']:.1f} day={stats['peak_day']:.0f} "
                     f"final_size={stats['final_size']:.1f} "
                     f"peak_isolated={stats['peak_isolated']:.1f}")
    return write_lines(path, lines)


# -------------------------------------------------------- prediction metrics
def prediction_metrics(observed, predicted, model: str, variable: str) -> PredictionMetric:
    """MSE and MAE between observed and predicted series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    n = min(len(obs), len(pred))
    error = pred[:n] - obs[:n]
    return PredictionMetric(model, variable, float(np.mean(error ** 2)),
                            float(np.mean(np.abs(error))))


def compare_models_on_data(estimates: dict) -> list:
    """Compute MSE/MAE for every fitted model on I and R."""
    metrics = []
    for model_name, result in estimates.items():
        if not result.get("predicted"):
            logger.warning("no prediction available for %s", model_name)
            continue
        for variable in ("I", "R"):
            metrics.append(prediction_metrics(result["observed"][variable],
                                              result["predicted"][variable],
                                              model_name, variable))
    return metrics


def write_model_comparison(path, metrics: list) -> bool:
    """Write the model prediction accuracy comparison."""
    lines = ["Model prediction accuracy comparison (fitted to Hubei data)",
             "model | variable | MSE | MAE", ""]
    for metric in metrics:
        lines.append(f"{metric.model} | {metric.variable} | {metric.mse:.4f} | {metric.mae:.4f}")
    if metrics:
        by_model = {}
        for metric in metrics:
            by_model.setdefault(metric.model, []).append(metric.mae)
        best = min(by_model, key=lambda k: float(np.mean(by_model[k])))
        lines.append("")
        lines.append(f"Best model by mean MAE: {best}")
    return write_lines(path, lines)


def write_sensitivity_outputs(df: pd.DataFrame, csv_path, summary_path) -> bool:
    """Write the sensitivity CSV and its summary text file."""
    try:
        df.to_csv(csv_path, index=False)
    except OSError as exc:
        logger.error("could not write %s: %s", csv_path, exc)
        return False
    return write_lines(summary_path, sensitivity_summary_lines(df))
