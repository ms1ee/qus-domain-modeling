"""Model evaluation: prediction errors, sensitivity analysis, latent-period
comparison, result consistency checks and the analysis summary report."""

import math
import os

import numpy as np
import pandas as pd

from io_utils import write_lines
from models.seir_model import SEIRModel

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")
LATENT_SCENARIOS = (
    ("no infectiousness during incubation (k=0)", 0.0),
    ("partial infectiousness during incubation (k=0.5)", 0.5),
    ("full infectiousness during incubation (k=1.0)", 1.0),
)


# ----------------------------------------------------------- prediction errors
def _align(observed, predicted):
    obs = np.asarray(observed, dtype=float).ravel()
    pred = np.asarray(predicted, dtype=float).ravel()
    n = min(obs.size, pred.size)
    if n == 0:
        raise ValueError("cannot compute error metrics on empty arrays")
    return obs[:n], pred[:n]


def mse(observed, predicted):
    """Mean squared error."""
    obs, pred = _align(observed, predicted)
    return float(np.mean((obs - pred) ** 2))


def mae(observed, predicted):
    """Mean absolute error."""
    obs, pred = _align(observed, predicted)
    return float(np.mean(np.abs(obs - pred)))


def compare_predictions(observed, predictions):
    """Compute MSE and MAE for each named prediction series.

    Returns
    -------
    dict with keys "metrics" (name -> {"MSE", "MAE"}) and "best_model"
    (lowest MSE).
    """
    metrics = {
        name: {"MSE": mse(observed, pred), "MAE": mae(observed, pred)}
        for name, pred in predictions.items()
    }
    best = min(metrics, key=lambda k: metrics[k]["MSE"]) if metrics else None
    return {"metrics": metrics, "best_model": best}


def write_model_comparison(path, observed_label, comparison):
    """Write the model comparison table to a text file."""
    lines = [
        "Model prediction comparison",
        f"Observed series: {observed_label}",
        "",
    ]
    for name, m in comparison["metrics"].items():
        lines.append(f"{name:<8} MSE = {m['MSE']:.4f}   MAE = {m['MAE']:.4f}")
    lines.append("")
    lines.append(f"Best model (lowest MSE): {comparison['best_model']}")
    return write_lines(path, lines)


# ------------------------------------------------------------- curve summaries
def curve_summary(result, N):
    """Peak infected, peak day, final epidemic size and final recovered count."""
    infected = np.asarray(result["I"], dtype=float)
    time = np.asarray(result["time"], dtype=float)
    peak_idx = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[peak_idx]),
        "peak_day": float(time[peak_idx]),
        "final_size": float(N - np.asarray(result["S"])[-1]),
        "final_recovered": float(np.asarray(result["R"])[-1]),
    }


def _relative_sensitivity(low, base, high, span):
    """Normalised sensitivity (relative output change / relative input change)."""
    if base == 0 or span == 0 or any(math.isnan(v) for v in (low, base, high)):
        return float("nan")
    return ((high - low) / base) / span


def run_sensitivity_analysis(base_config, variation, csv_path, summary_path):
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each of beta, sigma, gamma and r is decreased and increased by
    ``variation`` (relative) while the others are held fixed.

    Returns
    -------
    dict with keys "elasticity" (parameter -> metrics) and "most_sensitive".
    """
    base_model = SEIRModel(base_config)
    rows = []
    elasticity = {}
    span = 2.0 * float(variation)
    for name in SENSITIVITY_PARAMETERS:
        base_value = float(getattr(base_model, name))
        metrics_by_case = {}
        for label, factor in (("low", 1.0 - variation), ("base", 1.0), ("high", 1.0 + variation)):
            cfg = dict(base_config)
            cfg[name] = base_value * factor
            model = SEIRModel(cfg)
            result = model.run_simulation()
            metrics = curve_summary(result, model.N)
            metrics_by_case[label] = metrics
            rows.append({
                "parameter": name,
                "case": label,
                "factor": factor,
                "value": base_value * factor,
                **metrics,
                "R0_basic": result["R0_basic"],
            })
        elasticity[name] = {
            key: _relative_sensitivity(
                metrics_by_case["low"][key],
                metrics_by_case["base"][key],
                metrics_by_case["high"][key],
                span,
            )
            for key in ("peak_infected", "final_size")
        }

    os.makedirs(os.path.dirname(os.path.abspath(csv_path)), exist_ok=True)
    pd.DataFrame(rows).to_csv(csv_path, index=False)

    def _magnitude(name):
        value = elasticity[name]["final_size"]
        return -1.0 if math.isnan(value) else abs(value)

    most_sensitive = max(elasticity, key=_magnitude)
    lines = [
        "Sensitivity analysis of the SEIR model",
        f"Relative variation applied: +/-{variation:.0%}",
        "Elasticity = (relative change in output) / (relative change in parameter)",
        "",
    ]
    for name in SENSITIVITY_PARAMETERS:
        e = elasticity[name]
        lines.append(
            f"{name:<6} elasticity of final size = {e['final_size']:.4f}, "
            f"of peak infected = {e['peak_infected']:.4f}"
        )
    lines.append("")
    lines.append(f"Most influential parameter on final size: {most_sensitive}")
    lines.append(f"Detailed results: {csv_path}")
    write_lines(summary_path, lines)
    return {"elasticity": elasticity, "most_sensitive": most_sensitive}


def latent_period_comparison(base_config, path):
    """Compare SEIR outcomes with and without infectiousness during incubation.

    Returns
    -------
    dict mapping scenario label to its curve summary.
    """
    results = {}
    lines = ["Latent-period infectiousness comparison", ""]
    for label, k in LATENT_SCENARIOS:
        cfg = dict(base_config)
        cfg["latent_infectiousness"] = k
        model = SEIRModel(cfg)
        metrics = curve_summary(model.run_simulation(), model.N)
        results[label] = metrics
        lines.append(
            f"{label}: peak infected = {metrics['peak_infected']:.2f} at day "
            f"{metrics['peak_day']:.0f}, final size = {metrics['final_size']:.2f}, "
            f"final recovered = {metrics['final_recovered']:.2f}"
        )
    base = results[LATENT_SCENARIOS[0][0]]
    lines.append("")
    for label, _k in LATENT_SCENARIOS[1:]:
        delta = results[label]["final_size"] - base["final_size"]
        lines.append(f"Change in final size vs. no infectiousness, {label}: {delta:+.2f}")
    write_lines(path, lines)
    return results


# ------------------------------------------------------------ consistency checks
def check_result_consistency(result, N, keys=("S", "E", "I", "R"), tol=1e-6):
    """Check that compartments sum to N, are non-negative and finite."""
    issues = []
    arrays = [np.asarray(result[k], dtype=float) for k in keys if k in result]
    if not arrays:
        return ["no compartments found in result"]
    total = np.sum(arrays, axis=0)
    if np.max(np.abs(total - N)) > tol * max(1.0, float(N)):
        issues.append("compartments do not sum to N")
    for k, arr in zip([k for k in keys if k in result], arrays):
        if not np.all(np.isfinite(arr)):
            issues.append(f"non-finite values in {k}")
        elif np.min(arr) < -tol * max(1.0, float(N)):
            issues.append(f"negative values in {k}")
    return issues


# ------------------------------------------------------------- summary report
def write_analysis_summary(path, sections):
    """Write the analysis report.

    Parameters
    ----------
    sections : dict
        Ordered mapping of section title to a list of text lines.
    """
    lines = ["Analysis summary", "=" * 60, ""]
    for title, body in sections.items():
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body if body else ["(no results)"])
        lines.append("")
    return write_lines(path, lines)
