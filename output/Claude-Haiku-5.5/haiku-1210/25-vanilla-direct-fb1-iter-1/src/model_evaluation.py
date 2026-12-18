"""Sensitivity analysis, prediction error metrics, model comparison, latent-period
and isolation/spatial scenario comparisons."""

from __future__ import annotations

from typing import Dict, List

import numpy as np
import pandas as pd

from config import write_text
from models.isolation_seir_model import IsolationSEIRModel, isolation_free_config
from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from models.base import merge_config
from parameter_estimation import predict_seir_curves  # noqa: F401  (kept for API symmetry)

SPATIAL_SCENARIOS = {
    "no_isolation": {"v1": 0.0, "v2": 0.0},
    "exposed_isolation_only": {"v1": 1.0 / 5.0, "v2": 0.0},
    "infectious_isolation_only": {"v1": 0.0, "v2": 1.0 / 3.0},
    "combined_isolation": {"v1": 1.0 / 5.0, "v2": 1.0 / 3.0},
}


def summarize_curve(time, curve) -> tuple:
    """Return (peak value, time of peak) of a curve."""
    curve = np.asarray(curve, dtype=float)
    index = int(np.argmax(curve))
    return float(curve[index]), float(np.asarray(time, dtype=float)[index])


def compute_errors(observed, predicted) -> Dict[str, float]:
    """Mean squared error and mean absolute error over finite paired values."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: observed {obs.shape} vs predicted {pred.shape}")
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not mask.any():
        raise ValueError("no finite observed/predicted pairs to evaluate")
    diff = pred[mask] - obs[mask]
    return {"mse": float(np.mean(diff ** 2)), "mae": float(np.mean(np.abs(diff))),
            "n": int(mask.sum())}


def run_parameter_sensitivity(configs: dict, variations) -> pd.DataFrame:
    """One-at-a-time sensitivity of SIR (beta, gamma) and SEIR (beta, sigma, gamma, r) outputs."""
    targets = {"SIR": ["beta", "gamma"], "SEIR": ["beta", "sigma", "gamma", "r"]}
    rows = []
    for model_name, params in targets.items():
        base = configs[model_name]
        for param in params:
            for delta in [0.0] + [float(v) for v in variations]:
                cfg = dict(base)
                cfg[param] = float(base[param]) * (1.0 + delta)
                if model_name == "SIR":
                    model = SIRModel(cfg)
                    res = model.run_simulation()
                    r0 = model.basic_reproduction_number
                else:
                    model = SEIRModel(cfg)
                    res = model.run_simulation()
                    r0 = res["R0_basic"]
                peak_i, peak_day = summarize_curve(res["time"], res["I"])
                rows.append({
                    "model": model_name,
                    "parameter": param,
                    "variation": round(delta, 6),
                    "parameter_value": float(cfg[param]),
                    "basic_reproduction_number": float(r0),
                    "peak_infectious": peak_i,
                    "peak_day": peak_day,
                    "final_susceptible": float(res["S"][-1]),
                    "final_recovered": float(res["R"][-1]),
                })
    return pd.DataFrame(rows)


def write_sensitivity_summary(df: pd.DataFrame, path) -> None:
    """Write elasticities of the peak infectious count with respect to each parameter."""
    lines = ["Sensitivity analysis summary",
             "Elasticity = relative change in peak infectious count / relative change in parameter",
             "(computed between the lowest and highest variation).", ""]
    most_sensitive = {}
    for model_name, group in df.groupby("model"):
        best = (None, 0.0)
        lines.append(f"{model_name} model")
        for param, sub in group.groupby("parameter"):
            base_rows = sub[sub["variation"] == 0.0]
            if base_rows.empty:
                continue
            base_peak = float(base_rows["peak_infectious"].iloc[0])
            base_value = float(base_rows["parameter_value"].iloc[0])
            lo = sub.loc[sub["variation"].idxmin()]
            hi = sub.loc[sub["variation"].idxmax()]
            d_param = (hi["parameter_value"] - lo["parameter_value"]) / base_value if base_value else 0.0
            d_peak = (hi["peak_infectious"] - lo["peak_infectious"]) / base_peak if base_peak else 0.0
            elasticity = d_peak / d_param if d_param else 0.0
            lines.append(f"  {param}: base peak I = {base_peak:.2f}, peak range "
                         f"[{lo['peak_infectious']:.2f}, {hi['peak_infectious']:.2f}], "
                         f"elasticity = {elasticity:.3f}")
            if abs(elasticity) > abs(best[1]):
                best = (param, elasticity)
        most_sensitive[model_name] = best
        lines.append("")
    lines.append("Most sensitive parameter per model:")
    for model_name, (param, value) in most_sensitive.items():
        lines.append(f"  {model_name}: {param} (elasticity {value:.3f})")
    write_text(path, "\n".join(lines) + "\n")


def run_model_comparison(series: dict, sir_fit: dict, seir_fit: dict) -> dict:
    """Compare prediction errors of SIR, SEIR and a persistence baseline on I and R."""
    I_obs = np.asarray(series["I"], dtype=float)
    R_obs = np.asarray(series["R"], dtype=float)
    persistence_I = np.concatenate([[np.nan], I_obs[:-1]])
    persistence_R = np.concatenate([[np.nan], R_obs[:-1]])
    results = {
        "SIR": {"I": compute_errors(I_obs, sir_fit["predicted_I"]),
                "R": compute_errors(R_obs, sir_fit["predicted_R"])},
        "SEIR": {"I": compute_errors(I_obs, seir_fit["predicted_I"]),
                 "R": compute_errors(R_obs, seir_fit["predicted_R"])},
        "Persistence baseline": {"I": compute_errors(I_obs, persistence_I),
                                 "R": compute_errors(R_obs, persistence_R)},
    }
    best = min(results, key=lambda name: results[name]["I"]["mse"])
    results["best_model_for_I"] = best
    return results


def write_model_comparison(results: dict, path) -> None:
    """Write MSE and MAE table and conclusions to results/model_comparison.txt."""
    lines = ["Model prediction error comparison (observed vs. predicted)", ""]
    lines.append(f"{'model':<24}{'variable':<10}{'MSE':>16}{'MAE':>16}{'n':>6}")
    for name in ("SIR", "SEIR", "Persistence baseline"):
        for var in ("I", "R"):
            e = results[name][var]
            lines.append(f"{name:<24}{var:<10}{e['mse']:>16.2f}{e['mae']:>16.2f}{e['n']:>6}")
    lines += ["", f"Conclusion: lowest MSE for infectious I is {results['best_model_for_I']}."]
    lines.append("Persistence baseline predicts each day's value from the previous day.")
    write_text(path, "\n".join(lines) + "\n")


def run_latent_period_comparison(seir_config: dict, factors=(0.0, 1.0)) -> dict:
    """Compare SEIR outputs with (factor > 0) and without infectiousness during incubation."""
    results = {}
    for factor in factors:
        cfg = dict(seir_config)
        cfg["latent_infectiousness"] = float(factor)
        model = SEIRModel(cfg)
        res = model.run_simulation()
        peak_i, peak_day = summarize_curve(res["time"], res["I"])
        label = "without_latent_infectiousness" if factor == 0 else f"latent_infectiousness_{factor:g}"
        results[label] = {
            "latent_infectiousness": float(factor),
            "R0_basic": float(res["R0_basic"]),
            "peak_infectious": peak_i,
            "peak_day": peak_day,
            "max_exposed": float(res["E"].max()),
            "final_recovered": float(res["R"][-1]),
            "total_infected": float(model.N - res["S"][-1]),
        }
    return results


def write_latent_period_comparison(results: dict, path) -> None:
    """Write the latent-period comparison table."""
    keys = ["R0_basic", "peak_infectious", "peak_day", "max_exposed", "final_recovered", "total_infected"]
    labels = list(results.keys())
    lines = ["Latent (incubation) period infectiousness comparison", ""]
    lines.append(f"{'metric':<20}" + "".join(f"{label:>34}" for label in labels))
    for key in keys:
        lines.append(f"{key:<20}" + "".join(f"{results[label][key]:>34.4f}" for label in labels))
    if len(labels) >= 2:
        base, other = results[labels[0]], results[labels[1]]
        lines += ["", f"Change in peak infectious count ({labels[1]} vs {labels[0]}): "
                      f"{other['peak_infectious'] - base['peak_infectious']:+.2f}",
                  f"Change in total infected: {other['total_infected'] - base['total_infected']:+.2f}"]
    write_text(path, "\n".join(lines) + "\n")


def run_isolation_comparison(config: dict):
    """Solve the isolation SEIR model with and without isolation measures. Returns (before, after)."""
    after = IsolationSEIRModel(config)
    after.solve_ode()
    before = IsolationSEIRModel(isolation_free_config(after.config))
    before.solve_ode()
    return before, after


def run_spatial_isolation_scenarios(base_config: dict) -> Dict[str, dict]:
    """Run the spatial model under different isolation strategies (same random seed)."""
    results = {}
    for name, overrides in SPATIAL_SCENARIOS.items():
        cfg = dict(base_config)
        cfg.update(overrides)
        model = SpatialBrownianModel(cfg)
        res = model.run_simulation()
        peak_i, peak_day = summarize_curve(res["time"], res["I"])
        results[name] = {
            "peak_infectious": peak_i,
            "peak_day": peak_day,
            "total_infected": float(res["E"][-1] + res["I"][-1] + res["R"][-1]),
            "final_recovered": float(res["R"][-1]),
        }
    return results
