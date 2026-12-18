"""Model evaluation: prediction errors, sensitivity, latent-period and isolation comparisons."""

import math

import numpy as np
import pandas as pd

from models.isolation_seir_model import DEFAULT_CONFIG as ISO_DEFAULTS
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel
from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULTS
from models.spatial_brownian_model import SpatialBrownianModel
from validation import merge_config

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")
PERTURBATIONS = (-0.2, -0.1, 0.0, 0.1, 0.2)

SPATIAL_ISOLATION_STRATEGIES = {
    "no_isolation": {"v1": 0.0, "v2": 0.0},
    "exposed_isolation_only": {"v1": 1.0 / 5.0, "v2": 0.0},
    "infectious_isolation_only": {"v1": 0.0, "v2": 1.0 / 3.0},
    "combined_isolation": {"v1": 1.0 / 5.0, "v2": 1.0 / 3.0},
}


def prediction_errors(observed, predicted):
    """Compute MSE, MAE and RMSE between observations and predictions."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"Shape mismatch: observed {obs.shape} vs predicted {pred.shape}")
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not np.any(mask):
        raise ValueError("No finite overlapping values to compare")
    err = pred[mask] - obs[mask]
    mse = float(np.mean(err ** 2))
    return {"MSE": mse, "MAE": float(np.mean(np.abs(err))), "RMSE": math.sqrt(mse)}


def compare_models(series, estimates):
    """Compare the fitted models' predictions of active cases against observations.

    Returns ``{"rows": [...], "best": name_or_None}``; the best model has the
    smallest MSE among successfully fitted models.
    """
    I_obs = np.asarray(series["I"], dtype=float)
    rows = []
    for name in ("SI", "SIR", "SEIR"):
        est = estimates.get(name, {})
        if "error" in est or "predicted_I" not in est:
            rows.append({"model": name, "MSE": math.nan, "MAE": math.nan, "RMSE": math.nan,
                         "status": "fit failed"})
            continue
        errors = prediction_errors(I_obs, est["predicted_I"])
        rows.append({"model": name, **errors, "status": "ok"})
    valid = [r for r in rows if r["status"] == "ok"]
    best = min(valid, key=lambda r: r["MSE"])["model"] if valid else None
    return {"rows": rows, "best": best}


def seir_outputs(config):
    """Run an SEIR simulation and return the key outputs used for sensitivity."""
    model = SEIRModel(config)
    res = model.run_simulation()
    I = res["I"]
    peak_idx = int(np.argmax(I))
    return {
        "R0_basic": float(res["R0_basic"]),
        "peak_infectious": float(I[peak_idx]),
        "peak_day": float(res["time"][peak_idx]),
        "final_size": float(model.N - res["S"][-1]),
    }


def sensitivity_analysis(base_config=None, perturbations=PERTURBATIONS):
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter in SENSITIVITY_PARAMETERS is perturbed by the relative
    amounts in ``perturbations``. Returns ``(DataFrame, elasticities)`` where
    elasticities holds the central-difference elasticity (relative output change
    per relative input change, using +/-10%) for each parameter.
    """
    base = merge_config(SEIR_DEFAULTS, base_config)
    rows = []
    for param in SENSITIVITY_PARAMETERS:
        for pert in perturbations:
            cfg = dict(base)
            cfg[param] = base[param] * (1.0 + pert)
            outputs = seir_outputs(cfg)
            rows.append({"parameter": param, "perturbation": pert, "value": cfg[param], **outputs})
    df = pd.DataFrame(rows)

    elasticities = {}
    for param in SENSITIVITY_PARAMETERS:
        sub = {round(r["perturbation"], 6): r for r in rows if r["parameter"] == param}
        lo, base_row, hi = sub[-0.1], sub[0.0], sub[0.1]
        elasticity = {}
        for key in ("peak_infectious", "R0_basic", "final_size"):
            y0 = base_row[key]
            if y0 == 0:
                elasticity[key] = math.nan
            else:
                elasticity[key] = ((hi[key] - lo[key]) / y0) / 0.2
        elasticities[param] = elasticity
    return df, elasticities


def latent_period_comparison(base_config=None, latent_infectivity=1.0):
    """Compare SEIR outcomes without and with infectiousness during the latent period."""
    base = merge_config(SEIR_DEFAULTS, base_config)
    rows = []
    for label, lat in (("no_latent_infectivity", 0.0), ("with_latent_infectivity", latent_infectivity)):
        cfg = dict(base)
        cfg["latent_infectivity"] = lat
        model = SEIRModel(cfg)
        res = model.run_simulation()
        I = res["I"]
        E = res["E"]
        peak_idx = int(np.argmax(I))
        rows.append({
            "scenario": label,
            "latent_infectivity": lat,
            "R0_basic": float(res["R0_basic"]),
            "peak_infectious": float(I[peak_idx]),
            "peak_day": float(res["time"][peak_idx]),
            "peak_exposed": float(np.max(E)),
            "final_size": float(model.N - res["S"][-1]),
        })
    return rows


def compare_isolation(config=None):
    """Simulate the isolation SEIR model with and without isolation measures.

    The "without" scenario sets q, lambda_val and alpha to zero (no isolation).
    Returns a dict of scenario -> state arrays and summary statistics.
    """
    base = merge_config(ISO_DEFAULTS, config)
    no_iso = dict(base)
    no_iso.update({"q": 0.0, "lambda_val": 0.0, "alpha": 0.0})
    results = {}
    for label, cfg in (("without_isolation", no_iso), ("with_isolation", base)):
        model = IsolationSEIRModel(cfg)
        model.solve_ode()
        peak_idx = int(np.argmax(model.I))
        ever_infected = model.N - model.S - model.Sq
        results[label] = {
            "time": model.time,
            "S": model.S,
            "E": model.E,
            "I": model.I,
            "Sq": model.Sq,
            "Eq": model.Eq,
            "H": model.H,
            "R": model.R,
            "cumulative_infected": ever_infected,
            "peak_I": float(model.I[peak_idx]),
            "peak_day": float(model.time[peak_idx]),
            "final_cumulative_infected": float(ever_infected[-1]),
        }
    return results


def spatial_strategy_analysis(base_config=None):
    """Run the spatial model for each isolation strategy.

    Returns ``(rows, models)``: summary rows and a dict of strategy name -> model
    (the models hold their history and animation frames).
    """
    base = merge_config(SPATIAL_DEFAULTS, base_config)
    rows, models = [], {}
    for name, strategy in SPATIAL_ISOLATION_STRATEGIES.items():
        cfg = dict(base)
        cfg.update(strategy)
        model = SpatialBrownianModel(cfg)
        res = model.run_simulation()
        rows.append({
            "strategy": name,
            "v1": strategy["v1"],
            "v2": strategy["v2"],
            "peak_infectious": res["peak_infectious"],
            "peak_day": res["peak_day"],
            "peak_isolated": float(np.max(res["isolated"])),
            "final_ever_infected": res["final_ever_infected"],
        })
        models[name] = model
    return rows, models
