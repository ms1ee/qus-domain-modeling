"""Sensitivity analysis, prediction-error evaluation and comparative studies."""

import logging

import numpy as np
import pandas as pd

from models.isolation_seir_model import IsolationSEIRModel
from models.si_model import SIModel
from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel

logger = logging.getLogger(__name__)


def mean_squared_error(observed, predicted):
    """Mean squared error between two equal-length series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted series must have the same shape")
    return float(np.mean((obs - pred) ** 2))


def mean_absolute_error(observed, predicted):
    """Mean absolute error between two equal-length series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted series must have the same shape")
    return float(np.mean(np.abs(obs - pred)))


def _epidemic_metrics(res):
    """Peak infected, time of peak and final epidemic size of a run."""
    infected = res["I"]
    peak_index = int(np.argmax(infected))
    return {
        "R0_basic": float(res["R0_basic"]) if "R0_basic" in res else float("nan"),
        "peak_infected": float(infected[peak_index]),
        "peak_day": float(res["time"][peak_index]),
        "final_size": float(res["R"][-1]),
    }


def run_sensitivity_analysis(sir_cfg, seir_cfg, factors):
    """One-at-a-time sensitivity analysis of SIR and SEIR parameters.

    Each parameter is multiplied by every factor in ``factors`` while the
    others are kept at their base values.

    Returns:
        pandas.DataFrame with one row per (model, parameter, factor).
    """
    rows = []
    for factor in factors:
        for param in ("beta", "gamma"):
            cfg = dict(sir_cfg)
            cfg[param] = float(sir_cfg[param]) * float(factor)
            res = SIRModel(cfg).run_simulation()
            res["R0_basic"] = cfg["beta"] / cfg["gamma"]
            rows.append({"model": "SIR", "parameter": param,
                         "factor": float(factor), "value": cfg[param],
                         **_epidemic_metrics(res)})
    if seir_cfg is not None:
        for factor in factors:
            for param in ("beta", "sigma", "gamma"):
                cfg = dict(seir_cfg)
                cfg[param] = float(seir_cfg[param]) * float(factor)
                res = SEIRModel(cfg).run_simulation()
                rows.append({"model": "SEIR", "parameter": param,
                             "factor": float(factor), "value": cfg[param],
                             **_epidemic_metrics(res)})
    return pd.DataFrame(rows)


def summarize_sensitivity(df):
    """Return lines with elasticities of peak infected and final size.

    Elasticity = (relative change of output) / (relative change of input),
    computed between the lowest and highest factor.
    """
    lines = []
    ranking = []
    for (model, param), group in df.groupby(["model", "parameter"], sort=False):
        group = group.sort_values("factor")
        base_rows = group.loc[np.isclose(group["factor"], 1.0)]
        if base_rows.empty or len(group) < 2:
            continue
        base = base_rows.iloc[0]
        lo = group.iloc[0]
        hi = group.iloc[-1]
        span = hi["factor"] - lo["factor"]
        parts = []
        for metric in ("peak_infected", "final_size"):
            if base[metric] == 0 or span == 0:
                elasticity = float("nan")
            else:
                elasticity = ((hi[metric] - lo[metric]) / base[metric]) / span
            parts.append(f"{metric} elasticity = {elasticity:.4f}")
            if metric == "peak_infected" and np.isfinite(elasticity):
                ranking.append((abs(elasticity), f"{model}.{param}"))
        lines.append(f"{model} {param}: " + ", ".join(parts))
    if ranking:
        ranking.sort(reverse=True)
        order = " > ".join(name for _, name in ranking)
        lines.append(f"Parameter influence on peak infected (most to least): {order}")
    return lines


def build_fitted_configs(observed, population, sir_fit, seir_fit, days, dt):
    """Build SI/SIR/SEIR configurations from fitted parameters and data.

    Returns:
        dict with keys "si", "sir", and "seir" (None if no SEIR fit).
    """
    i0 = float(observed["I"][0])
    r0 = float(observed["R"][0])
    si_i0 = max(i0, 1.0)
    configs = {
        "si": {"N": population, "beta": sir_fit["parameters"]["beta"],
               "r": 1.0, "S0": population - si_i0, "I0": si_i0,
               "days": days, "dt": dt},
        "sir": {"N": population, "beta": sir_fit["parameters"]["beta"],
                "gamma": sir_fit["parameters"]["gamma"],
                "S0": population - i0 - r0, "I0": i0, "R0": r0,
                "days": days, "dt": dt},
        "seir": None,
    }
    if seir_fit is not None and "E" in observed:
        e0 = float(observed["E"][0])
        params = seir_fit["parameters"]
        configs["seir"] = {"N": population, "beta": params["beta"],
                           "sigma": params["sigma"], "gamma": params["gamma"],
                           "S0": population - e0 - i0 - r0, "E0": e0,
                           "I0": i0, "R0": r0, "days": days, "dt": dt}
    return configs


def compare_model_predictions(observed, population, sir_fit, seir_fit, days, dt):
    """Compare prediction errors (MSE, MAE) of SI, SIR and SEIR models.

    Returns:
        pandas.DataFrame with columns model, variable, MSE, MAE.
    """
    configs = build_fitted_configs(observed, population, sir_fit, seir_fit,
                                   days, dt)
    predictions = {"SI": {"I": SIModel(configs["si"]).run_simulation()["I"]}}
    sir_res = SIRModel(configs["sir"]).run_simulation()
    predictions["SIR"] = {"I": sir_res["I"], "R": sir_res["R"]}
    if configs["seir"] is not None:
        seir_res = SEIRModel(configs["seir"]).run_simulation()
        predictions["SEIR"] = {"I": seir_res["I"], "R": seir_res["R"]}

    rows = []
    for model, series in predictions.items():
        for variable, pred in series.items():
            obs = observed[variable]
            rows.append({
                "model": model,
                "variable": variable,
                "MSE": mean_squared_error(obs, pred),
                "MAE": mean_absolute_error(obs, pred),
            })
    return pd.DataFrame(rows)


def run_latent_period_comparison(seir_cfg, infectivities):
    """Compare SEIR epidemics with different infectiousness in the latent period.

    Args:
        seir_cfg: Base SEIR configuration.
        infectivities: Iterable of latent_infectivity values (0 = not infectious).

    Returns:
        pandas.DataFrame with one row per infectivity value.
    """
    rows = []
    population = float(seir_cfg["N"])
    for k in infectivities:
        cfg = dict(seir_cfg)
        cfg["latent_infectivity"] = float(k)
        res = SEIRModel(cfg).run_simulation()
        metrics = _epidemic_metrics(res)
        rows.append({
            "latent_infectivity": float(k),
            "R0_basic": metrics["R0_basic"],
            "peak_infected": metrics["peak_infected"],
            "peak_day": metrics["peak_day"],
            "final_size": metrics["final_size"],
            "total_infected": population - float(res["S"][-1]),
        })
    return pd.DataFrame(rows)


def run_isolation_comparison(isolation_cfg):
    """Run the isolation SEIR model with and without isolation measures.

    Returns:
        dict with "baseline" and "isolated" result dicts (time, I, S, N).
    """
    isolated = IsolationSEIRModel(isolation_cfg)
    isolated.solve_ode()
    baseline_cfg = dict(isolation_cfg)
    baseline_cfg.update({"q": 0.0, "alpha": 0.0, "deltaI": 0.0,
                         "deltaH": 0.0, "lambda_val": 0.0})
    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()
    return {
        "baseline": {"time": baseline.time, "I": baseline.I, "S": baseline.S,
                     "N": baseline.N},
        "isolated": {"time": isolated.time, "I": isolated.I, "S": isolated.S,
                     "N": isolated.N},
    }


def compare_isolation_strategies(spatial_cfg, repeats=3):
    """Compare spatial isolation strategies over several random seeds.

    Scenarios: no isolation, exposed isolation only (v1), infectious
    isolation only (v2), and combined isolation.

    Returns:
        pandas.DataFrame with mean peak infected, mean total infected and
        mean peak day for each scenario.
    """
    base_seed = int(spatial_cfg.get("seed") or 0)
    v1 = float(spatial_cfg["v1"])
    v2 = float(spatial_cfg["v2"])
    population = int(spatial_cfg["num_individuals"])
    scenarios = [
        ("no isolation", 0.0, 0.0),
        ("exposed isolation only", v1, 0.0),
        ("infectious isolation only", 0.0, v2),
        ("combined isolation", v1, v2),
    ]
    rows = []
    for name, rate_e, rate_i in scenarios:
        peaks, totals, peak_days = [], [], []
        for k in range(max(1, int(repeats))):
            cfg = dict(spatial_cfg)
            cfg.update({"v1": rate_e, "v2": rate_i, "snapshot_interval": 0,
                        "seed": base_seed + k})
            res = SpatialBrownianModel(cfg).run_simulation()
            peak_index = int(np.argmax(res["I"]))
            peaks.append(float(res["I"][peak_index]))
            peak_days.append(float(res["time"][peak_index]))
            totals.append(float(population - res["S"][-1]))
        rows.append({
            "scenario": name,
            "mean_peak_infected": float(np.mean(peaks)),
            "mean_total_infected": float(np.mean(totals)),
            "mean_peak_day": float(np.mean(peak_days)),
        })
    return pd.DataFrame(rows)
