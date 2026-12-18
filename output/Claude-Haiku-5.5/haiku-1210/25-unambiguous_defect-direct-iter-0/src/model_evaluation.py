"""Model evaluation: prediction errors, sensitivity, latent-period and spatial isolation analysis."""

import csv
import logging
import math
from pathlib import Path

import numpy as np

from models.integrators import rk4_integrate
from models.seir_model import SEIRModel, make_seir_rhs
from models.spatial_brownian_model import SpatialBrownianModel

logger = logging.getLogger("epidemic.evaluation")

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")
OUTPUT_KEYS = ("peak_infected", "peak_day", "final_recovered", "R0_basic")

ISOLATION_STRATEGIES = {
    "no_isolation": {"v1": 0.0, "v2": 0.0},
    "exposed_isolation_only": {"v1": 1.0 / 5.0, "v2": 0.0},
    "infectious_isolation_only": {"v1": 0.0, "v2": 1.0 / 3.0},
    "combined_isolation": {"v1": 1.0 / 5.0, "v2": 1.0 / 3.0},
}


# ---------------------------------------------------------------- prediction errors
def compute_error_metrics(observed, predicted):
    """Return the mean squared error (MSE) and mean absolute error (MAE)."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: observed {obs.shape} vs predicted {pred.shape}")
    if obs.size == 0:
        raise ValueError("cannot compute error metrics on empty arrays")
    error = pred - obs
    return {"MSE": float(np.mean(error ** 2)), "MAE": float(np.mean(np.abs(error)))}


def compare_model_predictions(observed, predictions):
    """Compare predictions of several models against observations.

    Parameters
    ----------
    observed : dict
        Variable name -> observed array.
    predictions : dict
        Model name -> {variable name -> predicted array}.

    Returns
    -------
    list of dict
        Rows with keys model, variable, MSE, MAE.
    """
    rows = []
    for model_name, pred in predictions.items():
        for var, obs in observed.items():
            if var in pred:
                rows.append({"model": model_name, "variable": var,
                             **compute_error_metrics(obs, pred[var])})
    return rows


def write_model_comparison(rows, path, notes=None):
    """Write the accuracy table and the best model per variable.

    Returns
    -------
    dict
        Variable name -> row of the model with the lowest MSE.
    """
    best = {}
    for row in rows:
        var = row["variable"]
        if var not in best or row["MSE"] < best[var]["MSE"]:
            best[var] = row
    lines = ["Model prediction accuracy comparison", "=" * 60, "",
             f"{'model':<28}{'variable':<10}{'MSE':>18}{'MAE':>18}"]
    for row in rows:
        lines.append(f"{row['model']:<28}{row['variable']:<10}"
                     f"{row['MSE']:>18.4f}{row['MAE']:>18.4f}")
    lines += ["", "Best model per variable (lowest MSE):"]
    for var, row in best.items():
        lines.append(f"  {var}: {row['model']} (MSE={row['MSE']:.4f}, MAE={row['MAE']:.4f})")
    if notes:
        lines += ["", "Notes:"] + [f"  - {note}" for note in notes]
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return best


# ---------------------------------------------------------------- sensitivity
def _seir_outcomes(config):
    """Run the SEIR model and return the key outcomes."""
    model = SEIRModel(config)
    result = model.run_simulation()
    infected = result["I"]
    peak_index = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[peak_index]),
        "peak_day": float(result["time"][peak_index]),
        "final_recovered": float(result["R"][-1]),
        "R0_basic": float(result["R0_basic"]),
    }


def _elasticity(base, new, delta):
    """Relative output change divided by relative parameter change."""
    if delta == 0 or base == 0 or not math.isfinite(base):
        return float("nan")
    return ((new - base) / base) / delta


def run_sensitivity_analysis(base_config, relative_changes=(-0.2, -0.1, 0.1, 0.2),
                             parameters=SENSITIVITY_PARAMETERS):
    """One-at-a-time sensitivity analysis of the SEIR model.

    Returns
    -------
    list of dict
        One row per (parameter, relative change) with outcomes and elasticities.
    """
    base_cfg = dict(base_config)
    base = _seir_outcomes(base_cfg)
    rows = []
    for name in parameters:
        base_value = float(base_cfg[name])
        for delta in relative_changes:
            cfg = dict(base_cfg)
            cfg[name] = base_value * (1.0 + delta)
            outcome = _seir_outcomes(cfg)
            row = {"parameter": name, "relative_change": delta,
                   "parameter_value": cfg[name], **outcome}
            for key in OUTPUT_KEYS:
                row[f"elasticity_{key}"] = _elasticity(base[key], outcome[key], delta)
            rows.append(row)
    return rows


def rank_parameters(rows):
    """Rank parameters by mean absolute elasticity of peak and final size.

    Returns a list of (parameter, score) sorted from most to least influential.
    """
    scores = {}
    for name in dict.fromkeys(row["parameter"] for row in rows):
        values = []
        for row in rows:
            if row["parameter"] != name:
                continue
            for key in ("elasticity_peak_infected", "elasticity_final_recovered"):
                if math.isfinite(row[key]):
                    values.append(abs(row[key]))
        scores[name] = float(np.mean(values)) if values else float("nan")
    return sorted(scores.items(),
                  key=lambda kv: (not math.isfinite(kv[1]), -kv[1] if math.isfinite(kv[1]) else 0.0))


def write_sensitivity_csv(rows, path):
    """Write the sensitivity rows to a CSV file."""
    if not rows:
        raise ValueError("no sensitivity rows to write")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    return target


def write_sensitivity_summary(rows, base_outcomes, path):
    """Write a text summary of the sensitivity ranking."""
    lines = ["Sensitivity analysis summary (SEIR model)", "=" * 50, "", "Baseline outcomes:"]
    for key, value in base_outcomes.items():
        lines.append(f"  {key}: {value:.6g}")
    lines += ["", "Ranking by mean |elasticity| of peak_infected and final_recovered:"]
    for rank, (name, score) in enumerate(rank_parameters(rows), start=1):
        lines.append(f"  {rank}. {name}: {score:.4f}")
    lines += ["",
              "Interpretation: an elasticity of 1 means a 1% change in the parameter",
              "produces a 1% change in the outcome. Larger magnitudes indicate more",
              "influential parameters."]
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return target


# ---------------------------------------------------------------- latent period
def latent_period_comparison(base_config):
    """Compare SEIR runs with and without infectiousness during the latent period."""
    model = SEIRModel(base_config)
    y0 = [model.S0, model.E0, model.I0, model.R0]
    scenarios = {"without_latent_infectiousness": 0.0,
                 "with_latent_infectiousness": 1.0}
    results = {}
    for label, eps in scenarios.items():
        rhs = make_seir_rhs(model.beta, model.r, model.sigma, model.gamma, model.N,
                            e_infectivity=eps)
        traj = rk4_integrate(rhs, y0, model.days, model.dt)
        infected = traj[:, 2]
        peak_index = int(np.argmax(infected))
        log_start = math.log(max(infected[5], 1e-12))
        log_end = math.log(max(infected[15], 1e-12))
        results[label] = {
            "latent_infectiousness": eps,
            "peak_infected": float(infected[peak_index]),
            "peak_day": float(peak_index),
            "final_recovered": float(traj[-1, 3]),
            "total_infected": float(model.N - traj[-1, 0]),
            "early_growth_rate": float((log_end - log_start) / 10.0),
        }
    return results


def write_latent_comparison(results, path):
    """Write the latent-period comparison table and a short conclusion."""
    labels = list(results.keys())
    lines = ["Latent-period infectiousness comparison (SEIR)", "=" * 60, ""]
    metrics = ("peak_infected", "peak_day", "final_recovered", "total_infected",
               "early_growth_rate")
    lines.append(f"{'metric':<22}" + "".join(f"{label:>34}" for label in labels))
    for metric in metrics:
        lines.append(f"{metric:<22}" + "".join(f"{results[label][metric]:>34.4f}"
                                                 for label in labels))
    if len(labels) == 2:
        base, alt = results[labels[0]], results[labels[1]]
        lines += ["", "Difference (with - without):"]
        for metric in metrics:
            lines.append(f"  {metric}: {alt[metric] - base[metric]:+.4f}")
        direction = "larger" if alt["peak_infected"] > base["peak_infected"] else "smaller"
        lines += ["", f"Conclusion: allowing exposed individuals to transmit gives a {direction} "
                      "epidemic peak under the same parameters."]
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return target


# ---------------------------------------------------------------- consistency
def check_result_consistency(result, total, compartments, tol=1e-3):
    """Check non-negativity, finiteness and mass conservation of a result.

    Parameters
    ----------
    result : dict
        Model output containing arrays for ``compartments``.
    total : float
        Expected sum of the compartments at every time point.
    compartments : sequence of str
        Keys that together must sum to ``total``.
    tol : float
        Relative tolerance for conservation and negativity checks.

    Returns
    -------
    list of str
        Issue descriptions (empty when all checks pass).
    """
    issues = []
    arrays = {key: np.asarray(result[key], dtype=float) for key in compartments if key in result}
    for key, arr in arrays.items():
        if not np.all(np.isfinite(arr)):
            issues.append(f"{key} contains non-finite values")
        elif arr.size and np.min(arr) < -tol * total:
            issues.append(f"{key} becomes negative (min={np.min(arr):.4g})")
    if arrays:
        summed = sum(arrays.values())
        deviation = float(np.max(np.abs(summed - total)))
        if deviation > tol * total:
            issues.append(f"compartment sum deviates from {total} by up to {deviation:.4g}")
    for issue in issues:
        logger.warning("Consistency check: %s", issue)
    return issues


# ---------------------------------------------------------------- spatial isolation
def run_spatial_strategy_analysis(base_config, seeds=(1, 2, 3)):
    """Compare isolation strategies on the spatial model, averaged over seeds.

    Returns
    -------
    list of dict
        One row per strategy with mean peak and total infections and the
        reduction in total infections relative to ``no_isolation``.
    """
    rows = []
    for name, overrides in ISOLATION_STRATEGIES.items():
        peaks, totals, peak_days = [], [], []
        for seed in seeds:
            cfg = dict(base_config)
            cfg.update(overrides)
            cfg["seed"] = seed
            history = SpatialBrownianModel(cfg).run_simulation()
            infected = history["I"]
            peak_index = int(np.argmax(infected))
            peaks.append(float(infected[peak_index]))
            peak_days.append(float(peak_index))
            totals.append(float(history["time"].size and
                                (SpatialBrownianModel(cfg).num_individuals - history["S"][-1])))
        rows.append({
            "strategy": name,
            "exposed_isolation_rate": overrides["v1"],
            "infectious_isolation_rate": overrides["v2"],
            "mean_peak_infected": float(np.mean(peaks)),
            "mean_peak_day": float(np.mean(peak_days)),
            "mean_total_infected": float(np.mean(totals)),
        })
    baseline = rows[0]["mean_total_infected"]
    for row in rows:
        row["reduction_total_infected_pct"] = (
            100.0 * (baseline - row["mean_total_infected"]) / baseline if baseline > 0 else 0.0)
    return rows
