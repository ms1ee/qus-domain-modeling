"""Prediction error, model comparison, sensitivity and latent-period analyses (PRD 2.5)."""

import logging
import math
import os
from dataclasses import dataclass
from datetime import datetime

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel

LOGGER = logging.getLogger(__name__)
SENSITIVE_PARAMETERS = ("beta", "sigma", "gamma", "r")


@dataclass
class PredictionError:
    """Mean squared error and mean absolute error of a prediction."""

    mse: float
    mae: float


@dataclass
class SensitivityResult:
    """Relative change of an output metric caused by changing one parameter."""

    parameter_name: str
    variation_percent: float
    impact_metric: float


def compute_prediction_error(observed, predicted):
    """Return MSE and MAE between observed and predicted series."""
    obs = np.asarray(observed, dtype=float).ravel()
    pred = np.asarray(predicted, dtype=float).ravel()
    if obs.size == 0 or obs.size != pred.size:
        raise ValueError("observed and predicted must be non-empty and of equal length")
    if not (np.all(np.isfinite(obs)) and np.all(np.isfinite(pred))):
        raise ValueError("observed and predicted must be finite")
    diff = obs - pred
    return PredictionError(mse=float(np.mean(diff ** 2)), mae=float(np.mean(np.abs(diff))))


def compare_model_predictions(observed, predictions, path):
    """Compare named prediction series against observations and write a text report.

    Args:
        observed: observed infectious counts.
        predictions: dict mapping model name to predicted series.
        path: output text file.

    Returns:
        list of row dicts sorted by MSE (best first).
    """
    rows = []
    for name, pred in predictions.items():
        err = compute_prediction_error(observed, pred)
        rows.append({"model": name, "mse": err.mse, "mae": err.mae,
                     "rmse": math.sqrt(err.mse)})
    rows.sort(key=lambda row: row["mse"])
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    lines = ["Model comparison (prediction of infectious counts)",
             f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}", "",
             f"{'model':<14}{'MSE':>18}{'MAE':>18}{'RMSE':>18}"]
    for row in rows:
        lines.append(f"{row['model']:<14}{row['mse']:>18.4f}{row['mae']:>18.4f}"
                     f"{row['rmse']:>18.4f}")
    if rows:
        lines.append("")
        lines.append(f"Best model by MSE: {rows[0]['model']}")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return rows


def _seir_metrics(result):
    """Peak infectious count, peak day, final recovered and basic reproduction number."""
    infectious = result["I"]
    peak_idx = int(np.argmax(infectious))
    return {
        "peak_infectious": float(infectious[peak_idx]),
        "peak_day": int(result["time"][peak_idx]),
        "final_recovered": float(result["R"][-1]),
        "r0_basic": float(result["R0_basic"]),
    }


def run_sensitivity_analysis(base_config, csv_path, summary_path, variations):
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter in SENSITIVE_PARAMETERS is multiplied by (1 + v) for each v in
    variations. The impact metric is the percentage change of the peak infectious count.

    Returns:
        list of SensitivityResult objects; writes the CSV and summary text file.
    """
    base_result = SEIRModel(base_config).run_simulation()
    base_metrics = _seir_metrics(base_result)
    base_peak = base_metrics["peak_infectious"]
    rows, results = [], []
    for param in SENSITIVE_PARAMETERS:
        if param not in base_config:
            LOGGER.warning("parameter %s missing from base configuration", param)
            continue
        base_value = float(base_config[param])
        for variation in variations:
            cfg = dict(base_config)
            cfg[param] = base_value * (1.0 + variation)
            try:
                metrics = _seir_metrics(SEIRModel(cfg).run_simulation())
            except ValueError as exc:
                LOGGER.warning("sensitivity run skipped for %s: %s", param, exc)
                continue
            if base_peak > 0:
                impact = (metrics["peak_infectious"] - base_peak) / base_peak * 100.0
            else:
                impact = math.nan
            rows.append({
                "parameter_name": param,
                "variation_percent": variation * 100.0,
                "parameter_value": cfg[param],
                "peak_infectious": metrics["peak_infectious"],
                "peak_day": metrics["peak_day"],
                "final_recovered": metrics["final_recovered"],
                "r0_basic": metrics["r0_basic"],
                "impact_metric": impact,
            })
            results.append(SensitivityResult(param, variation * 100.0, impact))
    os.makedirs(os.path.dirname(csv_path) or ".", exist_ok=True)
    pd.DataFrame(rows).to_csv(csv_path, index=False)

    lines = ["Sensitivity analysis summary (SEIR model)",
             f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}", "",
             f"Baseline peak infectious: {base_peak:.2f} on day {base_metrics['peak_day']}",
             f"Baseline basic reproduction number: {base_metrics['r0_basic']:.4f}", ""]
    for param in SENSITIVE_PARAMETERS:
        subset = [r for r in results if r.parameter_name == param]
        if not subset:
            continue
        finite = [abs(r.impact_metric) for r in subset if math.isfinite(r.impact_metric)]
        max_impact = max(finite) if finite else math.nan
        lines.append(f"{param}: max |change in peak| = {max_impact:.2f}%")
    if rows:
        ranked = sorted(
            {r.parameter_name for r in results},
            key=lambda p: -max(abs(r.impact_metric) for r in results
                               if r.parameter_name == p and math.isfinite(r.impact_metric))
            if any(math.isfinite(r.impact_metric) for r in results if r.parameter_name == p)
            else 0.0)
        lines.append("")
        lines.append("Ranking by influence (most to least): " + ", ".join(ranked))
    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return results


def run_latent_period_comparison(base_config, path, factors=(0.0, 0.5, 1.0)):
    """Compare SEIR outputs when exposed individuals are infectious with factor epsilon.

    Returns:
        list of row dicts; writes a text comparison file.
    """
    rows = []
    for factor in factors:
        cfg = dict(base_config)
        cfg["latent_infectiousness"] = float(factor)
        result = SEIRModel(cfg).run_simulation()
        metrics = _seir_metrics(result)
        label = "no infectiousness in latent period" if factor == 0 else (
            f"latent infectiousness {factor:g}")
        rows.append({"label": label, "latent_infectiousness": float(factor), **metrics})
    base = rows[0]
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    lines = ["Latent period infectiousness comparison (SEIR model)",
             f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}", "",
             "R0_basic = beta*r*(epsilon/sigma + 1/gamma)", "",
             f"{'scenario':<38}{'peak_I':>12}{'peak_day':>10}{'final_R':>12}"
             f"{'R0':>10}{'d_peak%':>10}{'d_final%':>10}"]
    for row in rows:
        d_peak = ((row["peak_infectious"] - base["peak_infectious"])
                  / base["peak_infectious"] * 100.0) if base["peak_infectious"] else math.nan
        d_final = ((row["final_recovered"] - base["final_recovered"])
                   / base["final_recovered"] * 100.0) if base["final_recovered"] else math.nan
        row["peak_change_percent"] = d_peak
        row["final_change_percent"] = d_final
        lines.append(f"{row['label']:<38}{row['peak_infectious']:>12.2f}"
                     f"{row['peak_day']:>10d}{row['final_recovered']:>12.2f}"
                     f"{row['r0_basic']:>10.4f}{d_peak:>10.2f}{d_final:>10.2f}")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return rows
