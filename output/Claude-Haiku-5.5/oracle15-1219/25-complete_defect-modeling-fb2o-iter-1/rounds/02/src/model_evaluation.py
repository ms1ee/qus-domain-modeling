"""Prediction metrics, sensitivity analysis and latent-period comparison."""

import math
import os
from dataclasses import dataclass

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel


@dataclass
class PredictionMetric:
    """Prediction error metrics for one model."""

    model_name: str
    mse: float
    mae: float


@dataclass
class SensitivityAnalysis:
    """Relative change of model outputs caused by a parameter variation."""

    parameter_name: str
    variation_percent: float
    impact_on_result: float        # % change of the peak number of infected
    impact_on_final_size: float    # % change of the final epidemic size


@dataclass
class LatentPeriodComparison:
    """Outcome of an SEIR run with or without infectiousness in the latent period."""

    infectious_during_latent: bool
    peak_infected: float
    peak_day: int
    final_size: float


def compute_mse(observed, predicted):
    """Mean squared error between two equal-length sequences."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted must have the same shape")
    return float(np.mean((obs - pred) ** 2))


def compute_mae(observed, predicted):
    """Mean absolute error between two equal-length sequences."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted must have the same shape")
    return float(np.mean(np.abs(obs - pred)))


def evaluate_predictions(observed, predictions):
    """Compute MSE and MAE for each model prediction against the observations.

    Args:
        observed: Observed series.
        predictions: dict mapping model name to predicted series.

    Returns:
        list of PredictionMetric.
    """
    obs = np.asarray(observed, dtype=float)
    metrics = []
    for name, pred in predictions.items():
        pred_arr = np.asarray(pred, dtype=float)
        length = min(obs.size, pred_arr.size)
        if length == 0:
            raise ValueError(f"no overlapping samples for model {name}")
        metrics.append(PredictionMetric(
            model_name=name,
            mse=compute_mse(obs[:length], pred_arr[:length]),
            mae=compute_mae(obs[:length], pred_arr[:length]),
        ))
    return metrics


def write_model_comparison(path, metrics, sample_size):
    """Write the model comparison table and the best model (lowest MSE)."""
    lines = ["Model prediction accuracy comparison",
             f"Observed series: active infected I, {sample_size} daily values",
             "Evaluation: in-sample fit of parameters estimated from the same data",
             ""]
    for metric in metrics:
        lines.append(f"{metric.model_name:<8s} MSE = {metric.mse:.6g}    MAE = {metric.mae:.6g}")
    if metrics:
        best = min(metrics, key=lambda m: m.mse)
        lines.append("")
        lines.append(f"Best model by MSE: {best.model_name}")
    _write_text(path, lines)
    return path


def seir_outcomes(config):
    """Run an SEIR configuration and return (peak infected, final size fraction)."""
    result = SEIRModel(config).run_simulation()
    peak = float(np.max(result["I"]))
    final = float(result["R"][-1] / config["N"])
    return peak, final


def run_sensitivity_analysis(base_config, parameters=("beta", "sigma", "gamma"),
                             variations=(-20, -10, 10, 20)):
    """Vary each parameter by the given percentages and record output changes.

    Returns:
        list of SensitivityAnalysis, one per (parameter, variation).
    """
    base_peak, base_final = seir_outcomes(base_config)
    rows = []
    for name in parameters:
        if name not in base_config:
            raise ValueError(f"unknown parameter for sensitivity analysis: {name}")
        base_value = float(base_config[name])
        for variation in variations:
            cfg = dict(base_config)
            cfg[name] = base_value * (1.0 + variation / 100.0)
            peak, final = seir_outcomes(cfg)
            impact_peak = (peak - base_peak) / base_peak * 100.0 if base_peak else float("nan")
            impact_final = ((final - base_final) / base_final * 100.0
                            if base_final else float("nan"))
            rows.append(SensitivityAnalysis(name, float(variation),
                                            float(impact_peak), float(impact_final)))
    return rows


def rank_parameters(rows):
    """Estimate the elasticity of the peak to each parameter from the +/-10% runs.

    Returns:
        list of (parameter name, elasticity) sorted by absolute elasticity.
    """
    grouped = {}
    for row in rows:
        grouped.setdefault(row.parameter_name, {})[row.variation_percent] = row.impact_on_result
    ranking = []
    for name, impacts in grouped.items():
        up = impacts.get(10.0)
        down = impacts.get(-10.0)
        if up is None or down is None:
            elasticity = float("nan")
        else:
            elasticity = (up - down) / 20.0
        ranking.append((name, elasticity))
    ranking.sort(key=lambda item: -abs(item[1]) if math.isfinite(item[1]) else 0.0)
    return ranking


def write_sensitivity_csv(path, rows):
    """Write the sensitivity results to a CSV file."""
    frame = pd.DataFrame([{
        "parameter_name": r.parameter_name,
        "variation_percent": r.variation_percent,
        "impact_on_result": r.impact_on_result,
        "impact_on_final_size": r.impact_on_final_size,
    } for r in rows])
    _ensure_dir(path)
    frame.to_csv(path, index=False)
    return path


def write_sensitivity_summary(path, rows, base_config):
    """Write a text summary of the sensitivity analysis, ranked by elasticity."""
    lines = [
        "Sensitivity analysis summary",
        "Base SEIR configuration: "
        f"beta={base_config['beta']}, sigma={base_config['sigma']}, "
        f"gamma={base_config['gamma']}",
        "impact_on_result = % change of the peak number of infected",
        "impact_on_final_size = % change of the final epidemic size",
        "",
        "Parameters ranked by |elasticity| (% change of peak per % change of parameter):",
    ]
    for name, elasticity in rank_parameters(rows):
        lines.append(f"  {name:<8s} elasticity = {elasticity:.4f}")
    lines.append("")
    lines.append("Details:")
    for r in rows:
        lines.append(f"  {r.parameter_name:<8s} {r.variation_percent:+6.1f}%  "
                     f"peak {r.impact_on_result:+8.2f}%  "
                     f"final size {r.impact_on_final_size:+8.2f}%")
    _write_text(path, lines)
    return path


def run_latent_period_comparison(base_config):
    """Compare SEIR outcomes with and without infectiousness during the latent period.

    Returns:
        list of two LatentPeriodComparison (without, then with latent infectiousness).
    """
    comparisons = []
    for infectious in (False, True):
        cfg = dict(base_config)
        cfg["latent_infectiousness"] = 1.0 if infectious else 0.0
        result = SEIRModel(cfg).run_simulation()
        peak_index = int(np.argmax(result["I"]))
        comparisons.append(LatentPeriodComparison(
            infectious_during_latent=infectious,
            peak_infected=float(result["I"][peak_index]),
            peak_day=peak_index,
            final_size=float(result["R"][-1] / cfg["N"]),
        ))
    return comparisons


def write_latent_comparison(path, comparisons, base_config):
    """Write the latent-period comparison to a text file."""
    lines = [
        "Latent-period infectiousness comparison (SEIR)",
        f"Base configuration: N={base_config['N']}, beta={base_config['beta']}, "
        f"sigma={base_config['sigma']}, gamma={base_config['gamma']}",
        "",
    ]
    for comp in comparisons:
        label = "with infectiousness" if comp.infectious_during_latent else "without infectiousness"
        lines.append(f"{label}:")
        lines.append(f"  peak infected = {comp.peak_infected:.2f}")
        lines.append(f"  peak day      = {comp.peak_day}")
        lines.append(f"  final size    = {comp.final_size:.4f}")
        lines.append("")
    if len(comparisons) == 2:
        delta = comparisons[1].peak_infected - comparisons[0].peak_infected
        lines.append(f"Change in peak infected due to latent infectiousness: {delta:+.2f}")
    _write_text(path, lines)
    return path


def _ensure_dir(path):
    """Create the parent directory of ``path`` if needed."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)


def _write_text(path, lines):
    """Write a list of lines to a UTF-8 text file."""
    _ensure_dir(path)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
