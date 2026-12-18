"""Prediction metrics, sensitivity analysis, latent-period comparison and reporting (PRD 2.5, 2.6)."""

from dataclasses import dataclass
from datetime import datetime

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel


@dataclass
class PredictionError:
    """One error metric for one variable of one model."""

    metric_name: str
    value: float


def mean_squared_error(observed, predicted):
    """Mean squared error over the common length of the two series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    n = min(len(obs), len(pred))
    if n == 0:
        raise ValueError("empty series")
    return float(np.mean((obs[:n] - pred[:n]) ** 2))


def mean_absolute_error(observed, predicted):
    """Mean absolute error over the common length of the two series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    n = min(len(obs), len(pred))
    if n == 0:
        raise ValueError("empty series")
    return float(np.mean(np.abs(obs[:n] - pred[:n])))


def evaluate_predictions(observed, predicted):
    """Compute MSE and MAE for every variable present in both dictionaries."""
    errors = []
    for variable, obs in observed.items():
        if variable not in predicted:
            continue
        errors.append(PredictionError(f"MSE_{variable}",
                                      mean_squared_error(obs, predicted[variable])))
        errors.append(PredictionError(f"MAE_{variable}",
                                      mean_absolute_error(obs, predicted[variable])))
    return errors


def compare_models(observed, predictions):
    """Return {model_name: [PredictionError, ...]} for each model's predictions."""
    return {name: evaluate_predictions(observed, pred) for name, pred in predictions.items()}


def write_model_comparison(path, comparison, observed_length):
    """Write MSE/MAE of all models and a conclusion based on the MSE of I."""
    lines = ["Model prediction accuracy comparison", "=" * 40,
             f"Number of observed days: {observed_length}", ""]
    best_model, best_mse = None, float("inf")
    for model, errors in comparison.items():
        lines.append(f"Model: {model}")
        for error in errors:
            lines.append(f"  {error.metric_name}: {error.value:.4f}")
            if error.metric_name == "MSE_I" and error.value < best_mse:
                best_model, best_mse = model, error.value
        lines.append("")
    if best_model is not None:
        lines.append(f"Conclusion: {best_model} gives the smallest MSE for infectious "
                     f"cases (MSE_I = {best_mse:.4f}).")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return str(path)


# ------------------------------------------------------------ sensitivity
def _seir_metrics(config):
    """Summary metrics of one SEIR run used by the sensitivity analysis."""
    model = SEIRModel(config)
    result = model.run_simulation()
    peak_index = int(np.argmax(result["I"]))
    return {
        "peak_infected": float(result["I"][peak_index]),
        "peak_day": peak_index,
        "total_infected": float(model.N - result["S"][-1]),
        "final_recovered": float(result["R"][-1]),
        "R0_basic": float(result["R0_basic"]),
    }


def run_sensitivity_analysis(base_config,
                             parameters=("beta", "sigma", "gamma"),
                             variations=(-0.2, -0.1, 0.1, 0.2)):
    """Vary each parameter by the given relative amounts and record the outcome changes."""
    base_metrics = _seir_metrics(base_config)
    rows = [{"parameter": "baseline", "variation_percent": 0.0,
             "parameter_value": np.nan, **base_metrics, "peak_change_percent": 0.0}]
    for name in parameters:
        if name not in base_config:
            raise ValueError(f"parameter '{name}' not found in the base configuration")
        base_value = float(base_config[name])
        for variation in variations:
            cfg = dict(base_config)
            cfg[name] = base_value * (1.0 + variation)
            metrics = _seir_metrics(cfg)
            change = ((metrics["peak_infected"] - base_metrics["peak_infected"])
                      / base_metrics["peak_infected"] * 100.0)
            rows.append({"parameter": name, "variation_percent": variation * 100.0,
                         "parameter_value": cfg[name], **metrics,
                         "peak_change_percent": change})
    return pd.DataFrame(rows)


def write_sensitivity_summary(path, table):
    """Write the sensitivity index (% change of peak infection per % change of parameter)."""
    lines = ["Sensitivity analysis summary (SEIR model)", "=" * 44, ""]
    indices = {}
    for name in table["parameter"].unique():
        if name == "baseline":
            continue
        subset = table[(table["parameter"] == name) & (table["variation_percent"] != 0)]
        ratios = subset["peak_change_percent"] / subset["variation_percent"]
        indices[name] = float(ratios.mean())
        lines.append(f"{name}: mean sensitivity index on peak infection = {indices[name]:.3f}")
        lines.append(f"  peak infection range: {subset['peak_infected'].min():.1f} "
                     f"to {subset['peak_infected'].max():.1f}")
    if indices:
        most = max(indices, key=lambda key: abs(indices[key]))
        lines.append("")
        lines.append(f"Most influential parameter on peak infection: {most}")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return str(path)


# ------------------------------------------------------- latent period
def compare_latent_infectiousness(base_config, epsilon_infectious=0.5):
    """Compare SEIR runs without and with infectiousness during the incubation period."""
    scenarios = {"without_latent_infectiousness": 0.0,
                 "with_latent_infectiousness": float(epsilon_infectious)}
    results = {}
    for label, epsilon in scenarios.items():
        cfg = dict(base_config)
        cfg["epsilon"] = epsilon
        results[label] = {"epsilon": epsilon, **_seir_metrics(cfg)}
    return results


def write_latent_comparison(path, results):
    """Write the latent-period comparison table to a text file."""
    lines = ["Infectiousness during the incubation period: comparison", "=" * 56, ""]
    for label, metrics in results.items():
        lines.append(f"Scenario: {label} (relative infectiousness epsilon = {metrics['epsilon']})")
        lines.append(f"  peak infected: {metrics['peak_infected']:.2f} on day {metrics['peak_day']}")
        lines.append(f"  total infected by end: {metrics['total_infected']:.2f}")
        lines.append(f"  final recovered: {metrics['final_recovered']:.2f}")
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return str(path)


def write_seir_summary(path, result, model):
    """Write a short summary of the standard SEIR run."""
    lines = ["SEIR model summary", "=" * 18,
             f"N = {model.N}", f"beta = {model.beta}", f"sigma = {model.sigma}",
             f"gamma = {model.gamma}", f"R0 (beta/gamma) = {result['R0_basic']:.4f}",
             f"days simulated = {len(result['time']) - 1}",
             f"peak infected = {float(np.max(result['I'])):.2f} "
             f"on day {int(np.argmax(result['I']))}",
             f"final recovered = {float(result['R'][-1]):.2f}"]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return str(path)


# ------------------------------------------------------------- report
def write_analysis_summary(path, sections):
    """Write the analysis report. ``sections`` is a list of (title, list_of_lines)."""
    lines = ["Analysis Summary", "=" * 60,
             f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}", ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body)
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return str(path)
