"""Prediction error metrics, model comparison, sensitivity and latent-period studies."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)


@dataclass
class ModelEvaluation:
    """Prediction error of one model for one target series."""

    model_name: str
    target: str
    mse: float
    mae: float


@dataclass
class LatentPeriodComparison:
    """Outcome of an SEIR run with or without infectiousness in the latent period."""

    withInfectiousLatent: bool
    peakInfected: float
    peak_day: int
    final_size: float


def compute_mse(observed, predicted) -> float:
    """Mean squared error."""
    obs, pred = np.asarray(observed, float), np.asarray(predicted, float)
    if obs.shape != pred.shape or obs.size == 0:
        raise ValueError("observed and predicted series must have the same non-zero length")
    return float(np.mean((obs - pred) ** 2))


def compute_mae(observed, predicted) -> float:
    """Mean absolute error."""
    obs, pred = np.asarray(observed, float), np.asarray(predicted, float)
    if obs.shape != pred.shape or obs.size == 0:
        raise ValueError("observed and predicted series must have the same non-zero length")
    return float(np.mean(np.abs(obs - pred)))


def peak_metrics(result: dict, population: float) -> dict:
    """Peak infected value, its day and the final epidemic size (fraction of N)."""
    infected = np.asarray(result["I"], float)
    idx = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[idx]),
        "peak_day": idx,
        "final_size": float(result["R"][-1] / population),
    }


def predict_sir(processed: pd.DataFrame, beta: float, gamma: float, dt: float = 0.1) -> dict:
    """Run the SIR model from the first observed day for the length of the series."""
    first = processed.iloc[0]
    s0, i0, r0 = float(first["S"]), float(first["I"]), float(first["R"])
    days = len(processed) - 1
    model = SIRModel({"N": s0 + i0 + r0, "beta": beta, "gamma": gamma,
                      "S0": s0, "I0": i0, "R0": r0, "days": days, "dt": dt})
    return model.run_simulation()


def predict_seir(processed: pd.DataFrame, beta: float, sigma: float, gamma: float,
                 dt: float = 0.1) -> dict:
    """Run the SEIR model (r = 1, beta is the effective rate) over the series length."""
    first = processed.iloc[0]
    s0, e0, i0, r0 = (float(first[c]) for c in ("S", "E", "I", "R"))
    days = len(processed) - 1
    model = SEIRModel({"N": s0 + e0 + i0 + r0, "beta": beta, "sigma": sigma,
                       "gamma": gamma, "r": 1.0, "S0": s0, "E0": e0, "I0": i0,
                       "R0": r0, "days": days, "dt": dt})
    return model.run_simulation()


def evaluate_models(processed: pd.DataFrame, sir_params: dict, seir_params: dict) -> list:
    """Compare SIR, SEIR and a persistence baseline on active infections and removals."""
    sir_pred = predict_sir(processed, sir_params["beta"], sir_params["gamma"])
    seir_pred = predict_seir(processed, seir_params["beta"], seir_params["sigma"],
                             seir_params["gamma"])
    persistence = {}
    for col in ("I", "R"):
        series = processed[col].to_numpy(float)
        base = np.empty_like(series)
        base[0] = series[0]
        base[1:] = series[:-1]
        persistence[col] = base

    predictions = {
        "SIR": {"I": sir_pred["I"], "R": sir_pred["R"]},
        "SEIR": {"I": seir_pred["I"], "R": seir_pred["R"]},
        "Persistence baseline": persistence,
    }
    evaluations = []
    for model_name, preds in predictions.items():
        for target in ("I", "R"):
            observed = processed[target].to_numpy(float)
            evaluations.append(ModelEvaluation(
                model_name, target,
                compute_mse(observed, preds[target]),
                compute_mae(observed, preds[target])))
    return evaluations


def write_model_comparison(path, evaluations: list) -> str:
    """Write results/model_comparison.txt."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Model Prediction Accuracy Comparison", "=" * 60,
             f"{'model':<22}{'target':<8}{'MSE':>20}{'MAE':>20}"]
    for ev in evaluations:
        lines.append(f"{ev.model_name:<22}{ev.target:<8}{ev.mse:>20.6g}{ev.mae:>20.6g}")
    i_rows = [ev for ev in evaluations if ev.target == "I" and ev.model_name != "Persistence baseline"]
    if i_rows:
        best = min(i_rows, key=lambda e: e.mse)
        lines += ["", f"Best model for active infections (lowest MSE): {best.model_name}"]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return str(path)


def run_sensitivity_analysis(seir_config: dict, variations, parameters=("beta", "sigma", "gamma", "r")) -> list:
    """One-at-a-time sensitivity of SEIR outputs to relative parameter changes."""
    rows = []
    base_model = SEIRModel(seir_config)
    base_metrics = peak_metrics(base_model.run_simulation(), base_model.N)
    for metric, value in base_metrics.items():
        rows.append({"parameter": "baseline", "variation_percent": 0.0,
                     "output_metric": metric, "value": float(value)})
    for param in parameters:
        base_value = float(seir_config[param])
        for variation in variations:
            cfg = dict(seir_config)
            cfg[param] = base_value * (1.0 + variation)
            model = SEIRModel(cfg)
            metrics = peak_metrics(model.run_simulation(), model.N)
            for metric, value in metrics.items():
                rows.append({"parameter": param,
                             "variation_percent": round(variation * 100.0, 6),
                             "output_metric": metric, "value": float(value)})
    return rows


def write_sensitivity_outputs(rows: list, csv_path, summary_path) -> tuple:
    """Write the sensitivity CSV and a summary with elasticities of peak infected."""
    csv_path, summary_path = Path(csv_path), Path(summary_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows, columns=["parameter", "variation_percent", "output_metric", "value"]) \
        .to_csv(csv_path, index=False)

    baseline = {r["output_metric"]: r["value"] for r in rows if r["parameter"] == "baseline"}
    lines = ["Sensitivity Analysis Summary", "=" * 60,
             "Elasticity = (dY/Y) / (dp/p), estimated from +10% and -10% changes.",
             f"Baseline peak infected: {baseline.get('peak_infected', float('nan')):.2f}",
             f"Baseline final size: {baseline.get('final_size', float('nan')):.4f}", ""]
    elasticities = {}
    for param in sorted({r["parameter"] for r in rows if r["parameter"] != "baseline"}):
        def value_at(pct, metric):
            for r in rows:
                if r["parameter"] == param and r["output_metric"] == metric \
                        and abs(r["variation_percent"] - pct) < 1e-6:
                    return r["value"]
            return None
        plus = value_at(10.0, "peak_infected")
        minus = value_at(-10.0, "peak_infected")
        base = baseline.get("peak_infected", 0.0)
        if plus is not None and minus is not None and base:
            elasticities[param] = ((plus - minus) / base) / 0.2
            lines.append(f"{param:<8} elasticity of peak infected: {elasticities[param]:+.4f}")
    if elasticities:
        most = max(elasticities, key=lambda k: abs(elasticities[k]))
        lines += ["", f"Most influential parameter on peak infected: {most}"]
    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return str(csv_path), str(summary_path)


def run_latent_period_comparison(seir_config: dict) -> list:
    """Run SEIR with and without infectiousness during the latent period."""
    results = []
    for flag in (False, True):
        cfg = dict(seir_config)
        cfg["latent_infectious"] = flag
        model = SEIRModel(cfg)
        metrics = peak_metrics(model.run_simulation(), model.N)
        results.append(LatentPeriodComparison(flag, metrics["peak_infected"],
                                              metrics["peak_day"], metrics["final_size"]))
    return results


def write_latent_period_comparison(path, comparisons: list) -> str:
    """Write results/latent_period_comparison.txt."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Latent Period Infectiousness Comparison", "=" * 60,
             f"{'infectious in latent period':<30}{'peak infected':>16}"
             f"{'peak day':>12}{'final size':>14}"]
    for comp in comparisons:
        label = "yes" if comp.withInfectiousLatent else "no"
        lines.append(f"{label:<30}{comp.peakInfected:>16.2f}{comp.peak_day:>12d}"
                     f"{comp.final_size:>14.4f}")
    if len(comparisons) == 2:
        delta = comparisons[1].peakInfected - comparisons[0].peakInfected
        lines += ["", f"Change in peak infected when the latent period is infectious: {delta:+.2f}"]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return str(path)
