"""Model evaluation: prediction error metrics, sensitivity analysis and
latent-period (incubation infectiousness) comparison."""

import math

import numpy as np
import pandas as pd

from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel
from report_generator import write_text_lines

METRIC_NAMES = ("peak_infected", "peak_day", "final_size", "final_recovered")


def compute_error_metrics(observed, predicted):
    """Mean squared error, mean absolute error and RMSE of a prediction."""
    obs = np.asarray(observed, dtype=float).ravel()
    pred = np.asarray(predicted, dtype=float).ravel()
    if obs.size == 0:
        raise ValueError("observed series is empty")
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: observed {obs.shape} vs predicted {pred.shape}")
    if not (np.all(np.isfinite(obs)) and np.all(np.isfinite(pred))):
        raise ValueError("series contain non-finite values")
    err = pred - obs
    mse = float(np.mean(err ** 2))
    return {"MSE": mse, "MAE": float(np.mean(np.abs(err))), "RMSE": math.sqrt(mse)}


def write_model_comparison(path, metrics, observed_label="I"):
    """Write MSE/MAE/RMSE per model, ranked by MSE."""
    ranking = sorted(metrics.items(), key=lambda kv: kv[1]["MSE"])
    lines = [f"Model prediction accuracy against observed {observed_label} "
             f"(sorted by MSE)", "",
             f"{'Model':<10}{'MSE':>22}{'MAE':>22}{'RMSE':>22}"]
    for name, m in ranking:
        lines.append(f"{name:<10}{m['MSE']:>22.6g}{m['MAE']:>22.6g}{m['RMSE']:>22.6g}")
    if ranking:
        lines += ["", f"Best model by MSE: {ranking[0][0]}"]
    return write_text_lines(path, lines)


def scenario_metrics(result, population):
    """Peak infected, peak day, final epidemic size and final recovered count."""
    infected = np.asarray(result["I"], dtype=float)
    time = np.asarray(result["time"], dtype=float)
    idx = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[idx]),
        "peak_day": float(time[idx]),
        "final_size": float(population - result["S"][-1]),
        "final_recovered": float(result["R"][-1]),
    }


def _evaluate_seir(config):
    model = SEIRModel(config)
    result = model.run_simulation()
    metrics = scenario_metrics(result, model.N)
    metrics["R0_basic"] = float(result["R0_basic"])
    return metrics


def _make_row(scenario, change, cfg, metrics):
    return {
        "scenario": scenario,
        "relative_change": change,
        "beta": cfg["beta"],
        "sigma": cfg["sigma"],
        "gamma": cfg["gamma"],
        "R0_basic": metrics["R0_basic"],
        "peak_infected": metrics["peak_infected"],
        "peak_day": metrics["peak_day"],
        "final_size": metrics["final_size"],
        "final_recovered": metrics["final_recovered"],
    }


def run_sensitivity_analysis(base_config, relative_change=0.1,
                             parameters=("beta", "sigma", "gamma")):
    """One-at-a-time sensitivity of SEIR outputs to +/- relative_change.

    The normalised sensitivity coefficient is
    ((Y(+) - Y(-)) / Y0) / (2 * relative_change), i.e. the elasticity of the
    output with respect to the parameter.
    """
    if not isinstance(relative_change, (int, float)) or not 0 < relative_change < 1:
        raise ValueError("relative_change must lie in (0, 1)")
    cfg = dict(SEIR_DEFAULTS)
    cfg.update(base_config or {})
    for name in parameters:
        if name not in cfg:
            raise ValueError(f"unknown sensitivity parameter '{name}'")

    baseline = _evaluate_seir(cfg)
    rows = [_make_row("baseline", 0.0, cfg, baseline)]
    coefficients = {}
    for name in parameters:
        base_value = float(cfg[name])
        outcomes = {}
        for sign in (-1, 1):
            trial = dict(cfg)
            trial[name] = base_value * (1.0 + sign * relative_change)
            outcomes[sign] = _evaluate_seir(trial)
            rows.append(_make_row(name, sign * relative_change, trial, outcomes[sign]))
        coefficients[name] = {}
        for metric in METRIC_NAMES:
            base_val = baseline[metric]
            if base_val == 0:
                coefficients[name][metric] = float("nan")
            else:
                diff = outcomes[1][metric] - outcomes[-1][metric]
                coefficients[name][metric] = (diff / base_val) / (2.0 * relative_change)
    return {"rows": rows, "coefficients": coefficients, "baseline": baseline,
            "relative_change": relative_change}


def write_sensitivity_csv(path, rows):
    """Write the sensitivity scenario table as CSV."""
    frame = pd.DataFrame(rows)
    import os
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    frame.to_csv(path, index=False, float_format="%.6g")
    return path


def write_sensitivity_summary(path, analysis):
    """Write the sensitivity coefficients and baseline outputs as text."""
    base = analysis["baseline"]
    lines = [
        "Sensitivity analysis summary (SEIR model)",
        f"Relative parameter perturbation: +/-{analysis['relative_change'] * 100:.0f}%",
        "",
        "Baseline outputs:",
    ]
    for key, value in base.items():
        lines.append(f"  {key} = {value:.6g}")
    lines += ["", "Normalised sensitivity coefficients (elasticities):"]
    for name, coeffs in analysis["coefficients"].items():
        lines.append(f"  {name}:")
        for metric in METRIC_NAMES:
            lines.append(f"    {metric}: {coeffs[metric]:.4f}")
    lines += ["", "Interpretation: |coefficient| > 1 means the output is highly sensitive "
              "to the parameter; the sign gives the direction of the effect."]
    return write_text_lines(path, lines)


def effective_r0(beta, sigma, gamma, latent_infectivity):
    """Effective reproduction number when exposed individuals are infectious.

    R0 = beta * (k / sigma + 1 / gamma), with k the relative latent infectivity.
    """
    return beta * (latent_infectivity / sigma + 1.0 / gamma)


def compare_latent_infectivity(base_config, latent_infectivity=0.5):
    """Compare SEIR runs without and with infectiousness during the incubation period."""
    if latent_infectivity < 0:
        raise ValueError("latent_infectivity must be non-negative")
    cfg = dict(SEIR_DEFAULTS)
    cfg.update(base_config or {})
    scenarios = {
        "without_latent_infectiousness": 0.0,
        "with_latent_infectiousness": float(latent_infectivity),
    }
    outcome = {}
    for label, k in scenarios.items():
        trial = dict(cfg, latent_infectivity=k)
        metrics = _evaluate_seir(trial)
        metrics["latent_infectivity"] = k
        metrics["R0_effective"] = effective_r0(trial["beta"], trial["sigma"],
                                               trial["gamma"], k)
        outcome[label] = metrics
    return outcome


def write_latent_comparison(path, comparison):
    """Write the latent-period comparison table as text."""
    lines = ["Comparison of SEIR models with and without incubation-period infectiousness",
             ""]
    for label, m in comparison.items():
        lines.append(label)
        lines.append(f"  latent infectivity k = {m['latent_infectivity']:.4g}")
        lines.append(f"  effective R0 = {m['R0_effective']:.4f}")
        lines.append(f"  peak infected = {m['peak_infected']:.2f} at day {m['peak_day']:.1f}")
        lines.append(f"  final epidemic size = {m['final_size']:.2f}")
        lines.append(f"  final recovered = {m['final_recovered']:.2f}")
        lines.append("")
    names = list(comparison)
    if len(names) == 2:
        a, b = comparison[names[0]], comparison[names[1]]
        delta = b["final_size"] - a["final_size"]
        lines.append(f"Change in final epidemic size due to latent infectiousness: "
                     f"{delta:+.2f}")
        lines.append(f"Change in peak infected: "
                     f"{b['peak_infected'] - a['peak_infected']:+.2f}")
    return write_text_lines(path, lines)
