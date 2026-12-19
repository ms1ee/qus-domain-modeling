"""Model evaluation: prediction errors, sensitivity and latent-period study.

* compare_models: MSE and MAE of SIR, SEIR and a persistence baseline
* sensitivity_analysis: one-at-a-time parameter perturbation of the SEIR
  model for two scenarios; writes CSV and a summary with normalised
  sensitivity indices
* latent_period_comparison: SEIR with and without transmission during the
  incubation period
"""

import logging
import math

import numpy as np
import pandas as pd

from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel
from parameter_estimation import predict_seir, predict_sir

LOGGER = logging.getLogger("epidemic")

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma")
SENSITIVITY_METRICS = ("peak_I", "final_R", "total_infected")


def mse(observed, predicted):
    """Mean squared error between two equally long series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted shapes differ")
    return float(np.mean((obs - pred) ** 2))


def mae(observed, predicted):
    """Mean absolute error between two equally long series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted shapes differ")
    return float(np.mean(np.abs(obs - pred)))


def persistence_baseline(values):
    """Predict each day as the previous day's observed value."""
    arr = np.asarray(values, dtype=float)
    pred = np.empty_like(arr)
    pred[0] = arr[0]
    pred[1:] = arr[:-1]
    return pred


def compare_models(series, population, sir_fit, seir_fit, output_path):
    """Compare prediction accuracy of the fitted models.

    Returns a dict with "rows" (model, target, MSE, MAE), "best_model" and
    the summary lines written to ``output_path``.
    """
    i_obs = np.asarray(series["I"], dtype=float)
    r_obs = np.asarray(series["R"], dtype=float)
    days = i_obs.size - 1
    sir = predict_sir(sir_fit["beta"], sir_fit["gamma"], population,
                      i_obs[0], r_obs[0], days)
    seir = predict_seir(seir_fit["beta"], seir_fit["sigma"],
                        seir_fit["gamma"], population,
                        float(series["E"][0]), i_obs[0], r_obs[0], days)
    candidates = {
        "SIR": {"I": sir["I"], "R": sir["R"]},
        "SEIR": {"I": seir["I"], "R": seir["R"]},
        "Persistence baseline": {"I": persistence_baseline(i_obs),
                                 "R": persistence_baseline(r_obs)},
    }
    observed = {"I": i_obs, "R": r_obs}
    rows = []
    for name, preds in candidates.items():
        for target in ("I", "R"):
            rows.append({
                "model": name, "target": target,
                "MSE": mse(observed[target], preds[target]),
                "MAE": mae(observed[target], preds[target]),
            })
    i_rows = [row for row in rows if row["target"] == "I"]
    best = min(i_rows, key=lambda row: row["MSE"])["model"]

    lines = ["Model prediction accuracy (in-sample, daily values)",
             f"{'model':<22}{'target':<8}{'MSE':>16}{'MAE':>16}"]
    for row in rows:
        lines.append(f"{row['model']:<22}{row['target']:<8}"
                     f"{row['MSE']:>16.4f}{row['MAE']:>16.4f}")
    lines.append("")
    lines.append(f"Best model by MSE of I: {best}")
    lines.append("Conclusion: the model with the smallest I-error reproduces "
                 "the active case curve most closely.")
    with open(output_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return {"rows": rows, "best_model": best, "lines": lines,
            "predictions": candidates}


def epidemic_metrics(result, population):
    """Peak infected, its day, final removed and total infected count."""
    infected = np.asarray(result["I"], dtype=float)
    peak_idx = int(np.argmax(infected))
    return {
        "peak_I": float(infected[peak_idx]),
        "peak_day": float(result["time"][peak_idx]),
        "final_R": float(result["R"][-1]),
        "total_infected": float(population - result["S"][-1]),
    }


def _seir_config(base_config, overrides):
    """Merge SEIR defaults, a base configuration and scenario overrides."""
    cfg = dict(SEIR_DEFAULTS)
    cfg.update(base_config or {})
    cfg.update(overrides)
    return cfg


def _scenarios(high_beta):
    """Scenario definitions: the PRD baseline and a high-transmission case."""
    return {"prd_baseline": {},
            "high_transmission": {"beta": float(high_beta)}}


def sensitivity_analysis(base_config, factors, high_beta, csv_path,
                         summary_path):
    """One-at-a-time sensitivity of SEIR epidemic metrics.

    Each parameter in beta, sigma, gamma is multiplied by each factor.
    The normalised sensitivity index is the central-difference elasticity
    S = (dY / Y0) / (dP / P0) using the smallest and largest factors.

    Returns the list of summary lines.
    """
    factors = sorted(float(f) for f in factors)
    if len(factors) < 2 or factors[0] <= 0:
        raise ValueError("at least two positive sensitivity factors needed")
    lo, hi = factors[0], factors[-1]
    rows = []
    summary = ["Sensitivity analysis of the SEIR model",
               f"Factors: {factors}",
               "Index = (dY/Y0) / (dP/P0), central difference between "
               f"factors {lo} and {hi}", ""]
    for scenario, overrides in _scenarios(high_beta).items():
        full = _seir_config(base_config, overrides)
        base_model = SEIRModel(full)
        base_result = base_model.run_simulation()
        base_metrics = epidemic_metrics(base_result, base_model.N)
        rows.append({"scenario": scenario, "parameter": "baseline",
                     "factor": 1.0, "value": float("nan"),
                     **base_metrics})
        summary.append(f"Scenario: {scenario}")
        for param in SENSITIVITY_PARAMETERS:
            p0 = float(full[param])
            per_factor = {}
            for factor in factors:
                cfg = dict(full)
                cfg[param] = p0 * factor
                model = SEIRModel(cfg)
                metrics = epidemic_metrics(model.run_simulation(), model.N)
                per_factor[factor] = metrics
                rows.append({"scenario": scenario, "parameter": param,
                             "factor": factor, "value": p0 * factor,
                             **metrics})
            indices = {}
            for metric in SENSITIVITY_METRICS:
                y0 = base_metrics[metric]
                if abs(y0) < 1e-12:
                    indices[metric] = float("nan")
                else:
                    delta = (per_factor[hi][metric]
                             - per_factor[lo][metric]) / y0
                    indices[metric] = delta / (hi - lo)
            text = ", ".join(f"{m}={indices[m]:.4f}"
                             if not math.isnan(indices[m]) else f"{m}=n/a"
                             for m in SENSITIVITY_METRICS)
            summary.append(f"  {param:<6} base={p0:.4g}  {text}")
        summary.append("")
    frame = pd.DataFrame(rows, columns=["scenario", "parameter", "factor",
                                        "value", "peak_I", "peak_day",
                                        "final_R", "total_infected"])
    frame.to_csv(csv_path, index=False, float_format="%.6g")
    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(summary) + "\n")
    return summary


def latent_period_comparison(base_config, high_beta, output_path):
    """Compare SEIR with and without transmission in the incubation period.

    Returns the list of lines written to ``output_path``.
    """
    labels = {0.0: "no transmission while exposed",
              1.0: "full transmission while exposed"}
    lines = ["Latent (incubation) period infectiousness comparison",
             ""]
    for scenario, overrides in _scenarios(high_beta).items():
        full = _seir_config(base_config, overrides)
        lines.append(f"Scenario: {scenario} (beta={full['beta']})")
        lines.append(f"{'setting':<34}{'peak_I':>12}{'peak_day':>10}"
                     f"{'final_R':>12}{'total_inf':>12}")
        metrics_by_eps = {}
        for eps, label in labels.items():
            cfg = dict(full)
            cfg["latent_infectiousness"] = eps
            model = SEIRModel(cfg)
            metrics = epidemic_metrics(model.run_simulation(), model.N)
            metrics_by_eps[eps] = metrics
            lines.append(f"{label:<34}{metrics['peak_I']:>12.2f}"
                         f"{metrics['peak_day']:>10.0f}"
                         f"{metrics['final_R']:>12.2f}"
                         f"{metrics['total_infected']:>12.2f}")
        diff_peak = (metrics_by_eps[1.0]["peak_I"]
                     - metrics_by_eps[0.0]["peak_I"])
        diff_total = (metrics_by_eps[1.0]["total_infected"]
                      - metrics_by_eps[0.0]["total_infected"])
        lines.append(f"Difference (full - none): peak_I {diff_peak:+.2f}, "
                     f"total_infected {diff_total:+.2f}")
        lines.append("")
    with open(output_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return lines
