"""Model evaluation: error metrics, sensitivity, latent period and isolation."""

import math
from pathlib import Path

import numpy as np
import pandas as pd

from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel


def _ensure_parent(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)


def compute_error_metrics(observed, predicted):
    """Return {"MSE": ..., "MAE": ...} for two equally long series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted series must have equal length")
    if obs.size == 0:
        raise ValueError("cannot compute error metrics on empty series")
    diff = pred - obs
    return {"MSE": float(np.mean(diff ** 2)),
            "MAE": float(np.mean(np.abs(diff)))}


def summarize_epidemic(result, population):
    """Return peak infectious, peak day, final size and final susceptible."""
    infectious = np.asarray(result["I"], dtype=float)
    susceptible = np.asarray(result["S"], dtype=float)
    peak_day = int(np.argmax(infectious))
    return {
        "peak_infectious": float(infectious[peak_day]),
        "peak_day": peak_day,
        "final_size": float(population - susceptible[-1]),
        "final_susceptible": float(susceptible[-1]),
    }


def _pct_change(value, reference):
    if reference == 0:
        return float("nan")
    return 100.0 * (value - reference) / reference


def write_model_comparison(observed, predictions, path):
    """Compare model predictions with observations and write a text report.

    ``predictions`` maps a model name to its predicted series. Returns a
    dict mapping model names to their metrics.
    """
    rows = {name: compute_error_metrics(observed, pred)
            for name, pred in predictions.items()}
    if not rows:
        raise ValueError("no predictions supplied for comparison")
    best = min(rows, key=lambda name: rows[name]["MSE"])
    lines = [
        "Model prediction accuracy against observed daily active infections",
        "",
        f"{'Model':<14}{'MSE':>18}{'MAE':>18}",
    ]
    for name, metrics in rows.items():
        lines.append(f"{name:<14}{metrics['MSE']:>18.6g}"
                     f"{metrics['MAE']:>18.6g}")
    lines.extend(["", f"Best model by MSE: {best}",
                  "Persistence = previous day's observation (naive baseline)."])
    _ensure_parent(path)
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return rows


def run_sensitivity_analysis(base_config, parameters, factors,
                             csv_path, summary_path):
    """Vary each parameter by the given factors and record SEIR outcomes.

    Writes the full table to ``csv_path`` and elasticities with a text summary
    to ``summary_path``. Returns the results as a DataFrame.
    """
    base_model = SEIRModel(base_config)
    base_metrics = summarize_epidemic(base_model.run_simulation(),
                                      base_model.N)
    records = []
    for param in parameters:
        if param not in base_config:
            raise ValueError(f"unknown sensitivity parameter: {param}")
        for factor in factors:
            cfg = dict(base_config)
            cfg[param] = base_config[param] * factor
            model = SEIRModel(cfg)
            result = model.run_simulation()
            metrics = summarize_epidemic(result, model.N)
            records.append({
                "parameter": param,
                "factor": factor,
                "value": cfg[param],
                "R0_basic": result["R0_basic"],
                "peak_infectious": metrics["peak_infectious"],
                "peak_day": metrics["peak_day"],
                "final_size": metrics["final_size"],
                "peak_change_pct": _pct_change(metrics["peak_infectious"],
                                               base_metrics["peak_infectious"]),
                "final_size_change_pct": _pct_change(
                    metrics["final_size"], base_metrics["final_size"]),
            })
    df = pd.DataFrame(records)
    _ensure_parent(csv_path)
    df.to_csv(csv_path, index=False)

    lines = ["Sensitivity analysis of the SEIR model",
             "Base parameters: " + ", ".join(
                 f"{k}={base_config[k]}" for k in parameters),
             f"Base peak infectious = {base_metrics['peak_infectious']:.4f}, "
             f"base final size = {base_metrics['final_size']:.4f}",
             "",
             "Elasticity = (relative change of output) / (relative change of "
             "parameter), central difference between the extreme factors:"]
    elasticities = []
    for param in parameters:
        sub = df[df["parameter"] == param].sort_values("factor")
        lo, hi = sub.iloc[0], sub.iloc[-1]
        span = float(hi["factor"] - lo["factor"])
        for metric in ("peak_infectious", "final_size"):
            reference = base_metrics[metric]
            if reference == 0 or span == 0:
                elasticity = float("nan")
            else:
                elasticity = ((hi[metric] - lo[metric]) / reference) / span
            elasticities.append((param, metric, elasticity))
            lines.append(f"  {param:<8} {metric:<17} elasticity = "
                         f"{elasticity:.4f}")
    finite = [e for e in elasticities
              if e[1] == "final_size" and math.isfinite(e[2])]
    if finite:
        ranking = sorted(finite, key=lambda e: abs(e[2]), reverse=True)
        lines.append("")
        lines.append("Ranking by |elasticity| of final size: " + " > ".join(
            f"{p} ({abs(e):.3f})" for p, _, e in ranking))
    _ensure_parent(summary_path)
    Path(summary_path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return df


def compare_latent_infectiousness(base_configs, epsilons, path):
    """Compare SEIR outcomes with and without latent-period infectiousness.

    ``base_configs`` maps a label to a configuration; each is run with every
    latent infectiousness factor in ``epsilons`` (0.0 = non-infectious).
    Returns a DataFrame with all rows.
    """
    rows = []
    lines = ["Comparison of infectiousness during the incubation (latent) period",
             "latent_infectiousness = 0 means exposed individuals do not "
             "transmit.", ""]
    for label, base in base_configs.items():
        block = []
        reference = None
        for eps in epsilons:
            cfg = dict(base)
            cfg["latent_infectiousness"] = eps
            model = SEIRModel(cfg)
            metrics = summarize_epidemic(model.run_simulation(), model.N)
            row = {"configuration": label, "latent_infectiousness": eps,
                   "R0_basic": model.R0_basic, **metrics}
            if reference is None:
                reference = metrics
            row["peak_change_pct"] = _pct_change(
                metrics["peak_infectious"], reference["peak_infectious"])
            row["final_size_change_pct"] = _pct_change(
                metrics["final_size"], reference["final_size"])
            rows.append(row)
            block.append(row)
        lines.append(f"Configuration: {label}")
        lines.append(f"{'eps':>6}{'peak I':>14}{'peak day':>10}"
                     f"{'final size':>14}{'peak chg %':>13}{'final chg %':>13}")
        for row in block:
            lines.append(
                f"{row['latent_infectiousness']:>6.2f}"
                f"{row['peak_infectious']:>14.2f}{row['peak_day']:>10d}"
                f"{row['final_size']:>14.2f}"
                f"{row['peak_change_pct']:>13.2f}"
                f"{row['final_size_change_pct']:>13.2f}")
        lines.append("")
    df = pd.DataFrame(rows)
    _ensure_parent(path)
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return df


def _state_arrays(model, results):
    arrays = {name: results[name] for name in ("S", "E", "I", "Sq", "Eq",
                                               "H", "R", "time")}
    arrays["N"] = model.N
    return arrays


def compare_isolation_effect(iso_config):
    """Run the isolation model with and without isolation measures.

    Without isolation q and alpha are set to zero, which removes the
    susceptible and exposed isolation flows. Returns a dict with "with",
    "without", "N" and "metrics" entries.
    """
    with_model = IsolationSEIRModel(iso_config)
    with_results = with_model.solve_ode()
    no_cfg = dict(iso_config)
    no_cfg["q"] = 0.0
    no_cfg["alpha"] = 0.0
    without_model = IsolationSEIRModel(no_cfg)
    without_results = without_model.solve_ode()

    def metrics(model, res):
        infected = model.N - res["S"] - res["Sq"]
        peak = int(np.argmax(res["I"]))
        return {"peak_infectious": float(res["I"][peak]),
                "peak_day": peak,
                "ever_infected": float(infected[-1]),
                "hospitalised_peak": float(np.max(res["H"]))}

    return {
        "N": with_model.N,
        "with": _state_arrays(with_model, with_results),
        "without": _state_arrays(without_model, without_results),
        "metrics": {"with": metrics(with_model, with_results),
                    "without": metrics(without_model, without_results)},
    }


def evaluate_spatial_isolation(spatial_config):
    """Compare spatial epidemics with and without isolation over several seeds.

    Returns summary statistics (mean and standard deviation across runs) for
    the peak number of infectious individuals and the final epidemic size.
    """
    n_runs = require_count(spatial_config.get("n_runs", 3))
    base_seed = spatial_config.get("seed")
    base_seed = 0 if base_seed is None else int(base_seed)
    outcomes = {"with": [], "without": []}
    for offset in range(n_runs):
        for label in ("with", "without"):
            cfg = dict(spatial_config)
            cfg["seed"] = base_seed + offset
            if label == "without":
                cfg["v1"] = 0.0
                cfg["v2"] = 0.0
            model = SpatialBrownianModel(cfg)
            run = model.run_simulation()
            outcomes[label].append({
                "peak_infectious": float(np.max(run["I"])),
                "final_size": float(model.num_individuals - run["S"][-1]),
            })
    summary = {}
    for label, runs in outcomes.items():
        peaks = np.array([r["peak_infectious"] for r in runs])
        sizes = np.array([r["final_size"] for r in runs])
        summary[label] = {
            "peak_infectious_mean": float(peaks.mean()),
            "peak_infectious_std": float(peaks.std()),
            "final_size_mean": float(sizes.mean()),
            "final_size_std": float(sizes.std()),
        }
    base_peak = summary["without"]["peak_infectious_mean"]
    base_size = summary["without"]["final_size_mean"]
    summary["peak_reduction_pct"] = _pct_change(
        summary["with"]["peak_infectious_mean"], base_peak) * -1.0
    summary["final_size_reduction_pct"] = _pct_change(
        summary["with"]["final_size_mean"], base_size) * -1.0
    summary["n_runs"] = n_runs
    return summary


def require_count(value):
    """Return ``value`` as a positive integer run count."""
    count = int(value)
    if count < 1:
        raise ValueError("n_runs must be at least 1")
    return count
