"""Model evaluation: sensitivity analysis, prediction metrics, latent-period comparison
and the analysis summary report."""

from __future__ import annotations

import logging
import math
from datetime import datetime
from pathlib import Path
from typing import Mapping, Sequence

import numpy as np
import pandas as pd

from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel

logger = logging.getLogger(__name__)

SENSITIVE_PARAMETERS = ("beta", "sigma", "gamma", "r")
PERTURBATIONS = (-0.2, -0.1, 0.1, 0.2)


def summarize_seir(result: Mapping[str, np.ndarray]) -> dict:
    """Peak infectious count, peak day and final recovered count of an SEIR run."""
    infected = np.asarray(result["I"], dtype=float)
    peak_index = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[peak_index]),
        "peak_day": int(peak_index),
        "final_size": float(np.asarray(result["R"], dtype=float)[-1]),
    }


def compute_error_metrics(observed: Sequence[float], predicted: Sequence[float]) -> dict:
    """Mean squared error and mean absolute error."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted series must have the same length")
    if obs.size == 0:
        raise ValueError("cannot compute metrics on empty series")
    if not (np.all(np.isfinite(obs)) and np.all(np.isfinite(pred))):
        raise ValueError("series contain non-finite values")
    error = pred - obs
    return {"MSE": float(np.mean(error ** 2)), "MAE": float(np.mean(np.abs(error)))}


def run_sensitivity_analysis(base_config, csv_path, summary_path,
                             perturbations: Sequence[float] = PERTURBATIONS):
    """One-at-a-time sensitivity of SEIR peak infection to beta, sigma, gamma and r.

    Writes the full table to csv_path and an elasticity summary to summary_path.
    Returns (DataFrame, elasticities dict).
    """
    base = {**SEIR_DEFAULTS, **(base_config or {})}
    base_metrics = summarize_seir(SEIRModel(base).run_simulation())
    rows = [{"parameter": "baseline", "perturbation_percent": 0.0, **base_metrics}]
    low, high = min(perturbations), max(perturbations)
    elasticities: dict[str, float] = {}
    for name in SENSITIVE_PARAMETERS:
        peaks: dict[float, float] = {}
        for pert in perturbations:
            cfg = dict(base)
            cfg[name] = float(base[name]) * (1.0 + pert)
            metrics = summarize_seir(SEIRModel(cfg).run_simulation())
            rows.append({"parameter": name, "perturbation_percent": pert * 100.0, **metrics})
            peaks[pert] = metrics["peak_infected"]
        baseline_peak = base_metrics["peak_infected"]
        if baseline_peak > 0 and high != low:
            elasticities[name] = ((peaks[high] - peaks[low]) / baseline_peak) / (high - low)
        else:
            elasticities[name] = math.nan

    table = pd.DataFrame(rows)
    csv_out = Path(csv_path)
    csv_out.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(csv_out, index=False)

    ranked = sorted(elasticities.items(),
                    key=lambda item: abs(item[1]) if not math.isnan(item[1]) else -1.0,
                    reverse=True)
    lines = ["Sensitivity analysis summary (SEIR, peak infectious count)",
             f"Baseline peak infected: {base_metrics['peak_infected']:.2f} "
             f"on day {base_metrics['peak_day']}",
             f"Baseline final size (R): {base_metrics['final_size']:.2f}",
             "Elasticity = relative change of peak infected per relative change of parameter",
             ""]
    for name, value in ranked:
        lines.append(f"  {name}: elasticity = {value:.4f}")
    if ranked and not math.isnan(ranked[0][1]):
        lines.append(f"Most influential parameter: {ranked[0][0]}")
    summary_out = Path(summary_path)
    summary_out.parent.mkdir(parents=True, exist_ok=True)
    summary_out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return table, elasticities


def run_latent_period_comparison(base_config, path) -> dict:
    """Compare SEIR epidemics with and without infectiousness during the incubation period."""
    base = {**SEIR_DEFAULTS, **(base_config or {})}
    without = summarize_seir(SEIRModel({**base, "infectious_in_incubation": False}).run_simulation())
    with_latent = summarize_seir(SEIRModel({**base, "infectious_in_incubation": True}).run_simulation())
    result = {
        "with_infectiousness_peak": with_latent["peak_infected"],
        "without_infectiousness_peak": without["peak_infected"],
        "difference": with_latent["peak_infected"] - without["peak_infected"],
        "with_infectiousness_peak_day": with_latent["peak_day"],
        "without_infectiousness_peak_day": without["peak_day"],
        "with_infectiousness_final_size": with_latent["final_size"],
        "without_infectiousness_final_size": without["final_size"],
    }
    lines = ["Latent (incubation) period infectiousness comparison (SEIR)",
             "",
             f"Without infectiousness during incubation: peak I = {result['without_infectiousness_peak']:.2f} "
             f"(day {result['without_infectiousness_peak_day']}), final size R = "
             f"{result['without_infectiousness_final_size']:.2f}",
             f"With infectiousness during incubation:    peak I = {result['with_infectiousness_peak']:.2f} "
             f"(day {result['with_infectiousness_peak_day']}), final size R = "
             f"{result['with_infectiousness_final_size']:.2f}",
             f"Difference in peak infected (with - without) = {result['difference']:.2f}"]
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return result


def compare_models(observed_i, observed_r,
                   predictions: Mapping[str, tuple], path) -> list[dict]:
    """Compute MSE/MAE of each model's I and R predictions and write a comparison table."""
    obs_i = np.asarray(observed_i, dtype=float)
    obs_r = np.asarray(observed_r, dtype=float)
    rows: list[dict] = []
    for name, (pred_i, pred_r) in predictions.items():
        m_i = compute_error_metrics(obs_i, pred_i)
        m_r = compute_error_metrics(obs_r, pred_r)
        m_all = compute_error_metrics(np.concatenate([obs_i, obs_r]),
                                      np.concatenate([np.asarray(pred_i), np.asarray(pred_r)]))
        rows.append({"model": name, "MSE": m_all["MSE"], "MAE": m_all["MAE"],
                     "MSE_I": m_i["MSE"], "MAE_I": m_i["MAE"],
                     "MSE_R": m_r["MSE"], "MAE_R": m_r["MAE"]})
    lines = ["Model prediction error comparison (observed vs predicted, daily)",
             "",
             f"{'model':<8}{'MSE':>16}{'MAE':>16}{'MSE(I)':>16}{'MAE(I)':>16}{'MSE(R)':>16}{'MAE(R)':>16}"]
    for row in rows:
        lines.append(f"{row['model']:<8}{row['MSE']:>16.4e}{row['MAE']:>16.4e}"
                     f"{row['MSE_I']:>16.4e}{row['MAE_I']:>16.4e}"
                     f"{row['MSE_R']:>16.4e}{row['MAE_R']:>16.4e}")
    if rows:
        best = min(rows, key=lambda r: r["MSE"])
        lines += ["", f"Most accurate model (lowest combined MSE): {best['model']}"]
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return rows


def write_analysis_summary(path, sections: Mapping[str, Sequence[str]]) -> str:
    """Write the analysis report: one titled section per entry of ``sections``."""
    lines = ["Analysis Summary",
             f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
             "=" * 60, ""]
    for title, body in sections.items():
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body if body else ["(no data)"])
        lines.append("")
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    return str(out)
