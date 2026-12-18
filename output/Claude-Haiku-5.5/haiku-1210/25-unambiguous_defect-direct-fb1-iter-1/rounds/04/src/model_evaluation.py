"""Sensitivity analysis, model prediction comparison and scenario comparisons."""

import logging
import math
import os

import numpy as np
import pandas as pd

from app_config import DEFAULT_PARAMETERS
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")
SENSITIVITY_FACTORS = (0.8, 0.9, 1.0, 1.1, 1.2)

SPATIAL_STRATEGIES = {
    "no_isolation": {"v1": 0.0, "v2": 0.0},
    "exposed_isolation_only": {"v1": 1.0 / 5.0, "v2": 0.0},
    "infectious_isolation_only": {"v1": 0.0, "v2": 1.0 / 3.0},
    "full_isolation": {"v1": 1.0 / 5.0, "v2": 1.0 / 3.0},
    "strict_isolation": {"v1": 0.5, "v2": 0.5},
}


def prediction_errors(observed, predicted):
    """Return MSE, MAE and RMSE between observed and predicted arrays."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: {obs.shape} vs {pred.shape}")
    if obs.size == 0:
        raise ValueError("no values to compare")
    err = pred - obs
    mse = float(np.mean(err ** 2))
    return {"mse": mse, "mae": float(np.mean(np.abs(err))), "rmse": math.sqrt(mse)}


def compare_models(estimates, observed, path):
    """Compare in-sample prediction errors of SI, SIR, SEIR with a naive baseline.

    The NAIVE baseline predicts each day's value by the previous day's value.
    Returns the metrics dict and writes model_comparison.txt.
    """
    metrics = {}
    for model, est in estimates.items():
        preds = est.get("predictions")
        if not preds:
            metrics[model] = None
            continue
        metrics[model] = {var: prediction_errors(observed[var], preds[var])
                          for var in preds}
    metrics["NAIVE"] = {var: prediction_errors(observed[var][1:], observed[var][:-1])
                        for var in ("I", "R")}

    best = best_model(metrics)
    lines = ["Model prediction error comparison",
             "Errors are computed on daily Hubei active cases (I) and cumulative "
             "removals (R).",
             "SI has no removal state, so only I is evaluated for it.",
             "NAIVE predicts each day with the previous day's observed value.",
             ""]
    for model, per_var in metrics.items():
        lines.append(f"[{model}]")
        if per_var is None:
            lines.append("  not available (fit failed)")
            continue
        for var, m in per_var.items():
            lines.append(f"  {var}: MSE={m['mse']:.4g}, MAE={m['mae']:.4g}, "
                         f"RMSE={m['rmse']:.4g}")
    lines.append("")
    lines.append(f"Best model by MAE of I(t): {best}")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return metrics


def best_model(metrics):
    """Name of the model (excluding NAIVE) with the lowest MAE on I(t)."""
    candidates = {m: v["I"]["mae"] for m, v in metrics.items()
                  if v and m != "NAIVE" and "I" in v}
    if not candidates:
        return None
    return min(candidates, key=candidates.get)


def summarize_seir(result, population):
    """Peak infections, peak day, final size and final recovered for an SEIR run."""
    infectious = result["I"]
    peak = int(np.argmax(infectious))
    return {
        "peak_I": float(infectious[peak]),
        "peak_day": peak,
        "final_size": float((population - result["S"][-1]) / population),
        "final_R": float(result["R"][-1]),
    }


def run_sensitivity(base_config, csv_path, summary_path,
                    factors=SENSITIVITY_FACTORS):
    """One-at-a-time sensitivity of the SEIR model to beta, sigma, gamma and r.

    Each parameter is scaled by the given factors. The elasticity is the
    relative change of the output divided by the relative change of the
    parameter across the factor range.
    Returns a dict with "table" (DataFrame), "elasticity" and "elasticity_final".
    """
    base = dict(DEFAULT_PARAMETERS["SEIR"])
    base.update(base_config or {})
    factors = sorted(set(float(f) for f in factors) | {1.0})
    rows = []
    for name in SENSITIVITY_PARAMETERS:
        for factor in factors:
            cfg = dict(base)
            cfg[name] = float(base[name]) * factor
            model = SEIRModel(cfg)
            result = model.run_simulation()
            row = {"parameter": name, "factor": factor, "value": cfg[name],
                   "R0_basic": result["R0_basic"]}
            row.update(summarize_seir(result, model.N))
            rows.append(row)
    table = pd.DataFrame(rows)
    os.makedirs(os.path.dirname(csv_path), exist_ok=True)
    table.to_csv(csv_path, index=False, float_format="%.6g")

    lo, hi = factors[0], factors[-1]
    elasticity, elasticity_final = {}, {}
    for name in SENSITIVITY_PARAMETERS:
        sub = table[table["parameter"] == name].set_index("factor")
        for metric, store in (("peak_I", elasticity), ("final_size", elasticity_final)):
            base_val = float(sub.loc[1.0, metric])
            delta = float(sub.loc[hi, metric]) - float(sub.loc[lo, metric])
            if base_val == 0 or hi == lo:
                store[name] = float("nan")
            else:
                store[name] = (delta / base_val) / (hi - lo)

    lines = ["Sensitivity analysis of the SEIR model",
             f"Base parameters: beta={base['beta']}, sigma={base['sigma']}, "
             f"gamma={base['gamma']}, r={base['r']}, days={base['days']}",
             f"Factors applied: {', '.join(f'{f:g}' for f in factors)}",
             "Elasticity = (relative change of output) / (relative change of parameter)",
             ""]
    for name in SENSITIVITY_PARAMETERS:
        lines.append(f"{name}: elasticity(peak I)={elasticity[name]:.4f}, "
                     f"elasticity(final size)={elasticity_final[name]:.4f}")
    ranking = sorted(SENSITIVITY_PARAMETERS,
                     key=lambda p: -abs(elasticity[p]) if not math.isnan(elasticity[p]) else 0)
    lines.append("")
    lines.append("Ranking by |elasticity of peak I|: " + " > ".join(ranking))
    os.makedirs(os.path.dirname(summary_path), exist_ok=True)
    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return {"table": table, "elasticity": elasticity,
            "elasticity_final": elasticity_final}


def run_latent_comparison(base_config, path):
    """Compare SEIR runs without and with infectiousness during the latent period."""
    base = dict(DEFAULT_PARAMETERS["SEIR"])
    base.update(base_config or {})
    results = {}
    for label, flag in (("without_latent_infectiousness", False),
                        ("with_latent_infectiousness", True)):
        cfg = dict(base)
        cfg["latent_infectious"] = flag
        model = SEIRModel(cfg)
        result = model.run_simulation()
        summary = summarize_seir(result, model.N)
        summary["R0_basic"] = result["R0_basic"]
        results[label] = summary

    without = results["without_latent_infectiousness"]
    with_latent = results["with_latent_infectiousness"]
    lines = ["Comparison of SEIR models with and without latent-period infectiousness",
             f"Base parameters: beta={base['beta']}, sigma={base['sigma']}, "
             f"gamma={base['gamma']}, r={base['r']}, days={base['days']}",
             ""]
    for label, s in results.items():
        lines.append(f"[{label}]")
        lines.append(f"  R0 = {s['R0_basic']:.4f}")
        lines.append(f"  peak infectious = {s['peak_I']:.2f} on day {s['peak_day']}")
        lines.append(f"  final size = {s['final_size']:.4f}")
        lines.append(f"  final recovered = {s['final_R']:.2f}")
    lines.append("")
    lines.append(f"Peak infectious difference (with - without) = "
                 f"{with_latent['peak_I'] - without['peak_I']:.2f}")
    lines.append(f"Final size difference (with - without) = "
                 f"{with_latent['final_size'] - without['final_size']:.4f}")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return results


def _isolation_summary(model):
    """Peak infections and total ever-infected count for an isolation run."""
    peak = int(np.argmax(model.I))
    return {
        "peak_I": float(model.I[peak]),
        "peak_day": peak,
        "infected_total": float(model.N - model.S[-1] - model.Sq[-1]),
    }


def run_isolation_comparison(iso_config):
    """Run the isolation model with and without isolation measures.

    Baseline disables susceptible isolation (q), exposed isolation (alpha),
    release from isolation (lambda_val) and exposed-isolated progression (deltaH).
    Returns dict with "baseline", "isolated" (arrays) and "metrics".
    """
    cfg = dict(DEFAULT_PARAMETERS["ISOLATION_SEIR"])
    cfg.update(iso_config or {})
    baseline_cfg = dict(cfg, q=0.0, alpha=0.0, lambda_val=0.0, deltaH=0.0)

    isolated = IsolationSEIRModel(cfg)
    isolated.solve_ode()
    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()

    def arrays(model):
        return {"time": model.time, "S": model.S, "E": model.E, "I": model.I,
                "Sq": model.Sq, "Eq": model.Eq, "H": model.H, "R": model.R}

    base_sum = _isolation_summary(baseline)
    iso_sum = _isolation_summary(isolated)
    metrics = {
        "baseline": base_sum,
        "isolated": iso_sum,
        "peak_reduction_pct": (100.0 * (1 - iso_sum["peak_I"] / base_sum["peak_I"])
                               if base_sum["peak_I"] > 0 else float("nan")),
        "infected_reduction_pct": (100.0 * (1 - iso_sum["infected_total"] / base_sum["infected_total"])
                                   if base_sum["infected_total"] > 0 else float("nan")),
    }
    return {"baseline": arrays(baseline), "isolated": arrays(isolated), "metrics": metrics}


def run_spatial_strategies(base_config, csv_path, seeds=(1, 2)):
    """Compare isolation strategies on the spatial model (mean over seeds).

    Writes a CSV summary and returns the aggregated DataFrame.
    """
    cfg = dict(DEFAULT_PARAMETERS["SPATIAL"])
    cfg.update(base_config or {})
    rows = []
    for name, overrides in SPATIAL_STRATEGIES.items():
        for seed in seeds:
            run_cfg = dict(cfg)
            run_cfg.update(overrides)
            run_cfg["seed"] = seed
            model = SpatialBrownianModel(run_cfg)
            hist = model.run_simulation()
            population = model.num_individuals
            rows.append({
                "strategy": name,
                "seed": seed,
                "peak_infected": float(np.max(hist["I"])),
                "peak_day": int(np.argmax(hist["I"])),
                "attack_rate": float((population - hist["S"][-1]) / population),
                "isolation_person_days": float(np.sum(hist["isolated"])),
            })
            logger.info("Spatial strategy %s seed %d done", name, seed)
    df = pd.DataFrame(rows)
    summary = df.groupby("strategy", sort=False).mean(numeric_only=True)
    summary = summary.drop(columns=["seed"])
    os.makedirs(os.path.dirname(csv_path), exist_ok=True)
    summary.to_csv(csv_path, float_format="%.6g")
    return summary
