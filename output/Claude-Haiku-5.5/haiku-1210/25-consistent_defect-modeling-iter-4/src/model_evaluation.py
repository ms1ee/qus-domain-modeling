"""Model evaluation: sensitivity analysis, prediction error metrics,
model comparison and the latent-period infectiousness study."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")


@dataclass
class PredictionMetric:
    """Prediction error of one model against observed cumulative cases."""

    model_name: str
    mse: float
    mae: float


@dataclass
class LatentPeriodComparison:
    """Outcome of an SEIR run with or without infectiousness in the latent period."""

    with_infectious_latent: bool
    peak_infectious: float
    final_size: float
    peak_day: int


def prediction_metrics(observed, predicted) -> tuple:
    """Return (MSE, MAE) between observed and predicted series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    n = min(len(obs), len(pred))
    if n == 0:
        raise ValueError("Cannot compute prediction metrics on empty series")
    diff = obs[:n] - pred[:n]
    return float(np.mean(diff ** 2)), float(np.mean(np.abs(diff)))


def _seir_outcomes(result: dict, population: int) -> tuple:
    infectious = result["I"]
    peak_index = int(np.argmax(infectious))
    return float(infectious[peak_index]), float(population - result["S"][-1]), peak_index


def run_sensitivity_analysis(base_config: dict, ratio: float, csv_path: str,
                             summary_path: str) -> tuple:
    """One-at-a-time sensitivity of peak infection and final size to SEIR parameters.

    Each parameter is perturbed by +/- ``ratio``. The elasticity is the relative
    change in the output divided by the relative change in the input.
    Returns (DataFrame, summary_lines).
    """
    if not 0 < ratio < 1:
        raise ValueError("perturbation ratio must lie in (0, 1)")
    population = int(base_config["N"])
    base_peak, base_final, _ = _seir_outcomes(SEIRModel(base_config).run_simulation(), population)
    rows = []
    for parameter in SENSITIVITY_PARAMETERS:
        base_value = float(base_config[parameter])
        outcomes = {}
        for label, factor in (("minus", 1.0 - ratio), ("plus", 1.0 + ratio)):
            cfg = dict(base_config)
            cfg[parameter] = base_value * factor
            outcomes[label] = _seir_outcomes(SEIRModel(cfg).run_simulation(), population)
        peak_minus, final_minus = outcomes["minus"][0], outcomes["minus"][1]
        peak_plus, final_plus = outcomes["plus"][0], outcomes["plus"][1]
        elasticity_peak = (peak_plus - peak_minus) / (base_peak * 2 * ratio) if base_peak else 0.0
        elasticity_final = (final_plus - final_minus) / (base_final * 2 * ratio) if base_final else 0.0
        rows.append({
            "parameter": parameter,
            "perturbation_ratio": ratio,
            "value_minus": base_value * (1.0 - ratio),
            "value_plus": base_value * (1.0 + ratio),
            "peak_infectious_minus": peak_minus,
            "peak_infectious_plus": peak_plus,
            "final_size_minus": final_minus,
            "final_size_plus": final_plus,
            "elasticity_peak": elasticity_peak,
            "elasticity_final": elasticity_final,
            "impact_score": max(abs(elasticity_peak), abs(elasticity_final)),
        })
    frame = pd.DataFrame(rows)
    os.makedirs(os.path.dirname(os.path.abspath(csv_path)), exist_ok=True)
    frame.to_csv(csv_path, index=False)
    ranked = frame.sort_values("impact_score", ascending=False)
    summary = ["Sensitivity analysis summary", "=" * 40,
               f"Baseline peak infectious: {base_peak:.2f}",
               f"Baseline final size     : {base_final:.2f}",
               f"Perturbation ratio      : +/- {ratio:.0%}", "",
               "Parameters ranked by impact score:"]
    for _, row in ranked.iterrows():
        summary.append(f"  {row['parameter']:<6} impact={row['impact_score']:.4f} "
                       f"elasticity_peak={row['elasticity_peak']:+.4f} "
                       f"elasticity_final={row['elasticity_final']:+.4f}")
    summary.append("")
    summary.append(f"Most influential parameter: {ranked.iloc[0]['parameter']}")
    os.makedirs(os.path.dirname(os.path.abspath(summary_path)), exist_ok=True)
    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(summary) + "\n")
    return frame, summary


def simulate_predictions(processed: pd.DataFrame, population: int, estimates: dict) -> dict:
    """Simulate each fitted model over the observation window.

    Returns predicted cumulative infections: SI -> I; SIR and SEIR -> I + R.
    """
    cumulative = processed["cumulative_confirmed"].to_numpy(float)
    days = len(cumulative) - 1
    c0 = int(round(cumulative[0]))
    si = estimates["SI"]
    si_run = SIModel({"N": population, "beta": si.fitted_beta, "r": 1.0,
                      "S0": population - c0, "I0": c0, "days": days, "dt": 1.0}).run_simulation()
    i0 = int(round(processed["dailyI"].iloc[0]))
    r0 = int(round(processed["dailyR"].iloc[0]))
    sir = estimates["SIR"]
    sir_run = SIRModel({"N": population, "beta": sir.fitted_beta, "gamma": sir.fitted_gamma,
                        "S0": population - i0 - r0, "I0": i0, "R0": r0,
                        "days": days, "dt": 1.0}).run_simulation()
    e0 = int(round(processed["dailyE"].iloc[0]))
    seir = estimates["SEIR"]
    seir_run = SEIRModel({"N": population, "beta": seir.fitted_beta, "sigma": seir.fitted_sigma,
                          "gamma": seir.fitted_gamma, "r": 1.0,
                          "S0": population - e0 - i0 - r0, "E0": e0, "I0": i0, "R0": r0,
                          "days": days, "dt": 1.0}).run_simulation()
    return {
        "SI": si_run["I"],
        "SIR": sir_run["I"] + sir_run["R"],
        "SEIR": seir_run["I"] + seir_run["R"],
    }


def evaluate_models(processed: pd.DataFrame, population: int, estimates: dict,
                    path: str) -> list:
    """Compute MSE and MAE for each model and write results/model_comparison.txt."""
    observed = processed["cumulative_confirmed"].to_numpy(float)
    predictions = simulate_predictions(processed, population, estimates)
    metrics = []
    for name in ("SI", "SIR", "SEIR"):
        mse, mae = prediction_metrics(observed, predictions[name])
        metrics.append(PredictionMetric(name, mse, mae))
    best = min(metrics, key=lambda m: m.mse)
    lines = ["Model comparison: prediction error against observed cumulative confirmed cases",
             "=" * 70,
             f"{'Model':<8}{'MSE':>22}{'MAE':>22}"]
    for metric in metrics:
        lines.append(f"{metric.model_name:<8}{metric.mse:>22.4f}{metric.mae:>22.4f}")
    lines.append("")
    lines.append(f"Best model by MSE: {best.model_name}")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return metrics


def compare_latent_period(base_config: dict, eps: float, path: str) -> list:
    """Compare SEIR outcomes without (eps=0) and with (eps>0) infectious latent individuals."""
    results = []
    for with_latent, value in ((False, 0.0), (True, eps)):
        cfg = dict(base_config)
        cfg["latent_infectiousness"] = value
        run = SEIRModel(cfg).run_simulation()
        peak, final, peak_day = _seir_outcomes(run, int(cfg["N"]))
        results.append(LatentPeriodComparison(with_latent, peak, final, peak_day))
    lines = ["Latent-period infectiousness comparison", "=" * 60,
             f"Infectiousness of exposed individuals (eps) when enabled: {eps}", ""]
    for entry in results:
        label = "with infectious latent period" if entry.with_infectious_latent \
            else "without infectious latent period"
        lines.append(f"{label}:")
        lines.append(f"  peak infectious : {entry.peak_infectious:.2f}")
        lines.append(f"  peak day        : {entry.peak_day}")
        lines.append(f"  final size      : {entry.final_size:.2f}")
        lines.append("")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return results
