"""Sensitivity analysis, model prediction comparison and latent-period comparison."""

import logging
import math

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from reporting import write_text

logger = logging.getLogger(__name__)


def _seir_metrics(config):
    """Run one SEIR scenario and return summary metrics."""
    model = SEIRModel(config)
    result = model.run_simulation()
    I = result["I"]
    return {
        "R0_basic": result["R0_basic"],
        "peak_infected": float(np.max(I)),
        "peak_day": int(np.argmax(I)),
        "final_size": float(model.N - result["S"][-1]),
        "final_recovered": float(result["R"][-1]),
    }


def run_sensitivity_analysis(base_config, parameters=("beta", "sigma", "gamma", "r"),
                             factors=(0.8, 0.9, 1.0, 1.1, 1.2)):
    """Scale each parameter by the given factors and record the SEIR outcomes."""
    rows = []
    for name in parameters:
        for factor in factors:
            cfg = dict(base_config)
            cfg[name] = base_config[name] * factor
            metrics = _seir_metrics(cfg)
            rows.append({"parameter": name, "factor": factor, "value": cfg[name], **metrics})
    return rows


def _find_row(rows, name, factor):
    for row in rows:
        if row["parameter"] == name and abs(row["factor"] - factor) < 1e-9:
            return row
    raise KeyError(f"missing sensitivity row for {name} x {factor}")


def sensitivity_indices(rows, metric, delta=0.1):
    """Normalised sensitivity index (dY/Y) / (dp/p) from the +/-delta perturbations."""
    indices = {}
    names = []
    for row in rows:
        if row["parameter"] not in names:
            names.append(row["parameter"])
    for name in names:
        base = _find_row(rows, name, 1.0)[metric]
        high = _find_row(rows, name, round(1 + delta, 6))[metric]
        low = _find_row(rows, name, round(1 - delta, 6))[metric]
        if base == 0:
            indices[name] = float("nan")
        else:
            indices[name] = ((high - low) / base) / (2.0 * delta)
    return indices


def write_sensitivity_outputs(rows, csv_path, summary_path):
    """Write sensitivity CSV and summary text. Returns indices per metric."""
    df = pd.DataFrame(rows)
    csv_path = str(csv_path)
    df.to_csv(csv_path, index=False)
    result = {}
    lines = ["SENSITIVITY ANALYSIS SUMMARY (SEIR model)", "=" * 60,
             "Index = (relative change in output) / (relative change in parameter),",
             "computed from +/-10% perturbations.", ""]
    for metric in ("peak_infected", "final_size", "R0_basic"):
        indices = sensitivity_indices(rows, metric)
        result[metric] = indices
        lines.append(f"Metric: {metric}")
        for name, value in indices.items():
            lines.append(f"  {name}: {value:.4f}")
        lines.append("")
    ranked = sorted(result["peak_infected"].items(),
                    key=lambda item: -abs(item[1]) if not math.isnan(item[1]) else 0.0)
    lines.append("Ranking by influence on the peak of infection: " +
                 " > ".join(name for name, _ in ranked))
    write_text(summary_path, lines)
    logger.info("Sensitivity analysis written to %s", csv_path)
    return result


def _error_metrics(pred, obs):
    diff = np.asarray(pred, dtype=float) - np.asarray(obs, dtype=float)
    return float(np.mean(diff ** 2)), float(np.mean(np.abs(diff)))


def compare_models(S, E, I, R, sir_fit, seir_fit):
    """Compare in-sample prediction errors of SIR, SEIR and a persistence baseline.

    Returns {"metrics": {model: {I_MSE, I_MAE, R_MSE, R_MAE}}, "best_model": name,
             "notes": [...]}.
    """
    S, E, I, R = (np.asarray(a, dtype=float) for a in (S, E, I, R))
    days = len(I) - 1
    predictions = {}
    notes = []

    if sir_fit.get("success"):
        try:
            cfg = {
                "N": S[0] + I[0] + R[0],
                "beta": sir_fit["values"]["beta"], "gamma": sir_fit["values"]["gamma"],
                "S0": S[0], "I0": I[0], "R0": R[0], "days": days, "dt": 1.0,
            }
            out = SIRModel(cfg).run_simulation()
            predictions["SIR"] = (out["I"], out["R"])
        except ValueError as exc:
            notes.append(f"SIR prediction skipped: {exc}")

    if seir_fit.get("success"):
        try:
            cfg = {
                "N": S[0] + E[0] + I[0] + R[0],
                "beta": seir_fit["values"]["beta"], "sigma": seir_fit["values"]["sigma"],
                "gamma": seir_fit["values"]["gamma"], "r": 1.0,
                "S0": S[0], "E0": E[0], "I0": I[0], "R0": R[0],
                "days": days, "dt": 1.0,
            }
            out = SEIRModel(cfg).run_simulation()
            predictions["SEIR"] = (out["I"], out["R"])
        except ValueError as exc:
            notes.append(f"SEIR prediction skipped: {exc}")

    persist_I = np.concatenate([[I[0]], I[:-1]])
    persist_R = np.concatenate([[R[0]], R[:-1]])
    predictions["Persistence baseline"] = (persist_I, persist_R)

    metrics = {}
    for name, (pred_I, pred_R) in predictions.items():
        i_mse, i_mae = _error_metrics(pred_I, I)
        r_mse, r_mae = _error_metrics(pred_R, R)
        metrics[name] = {"I_MSE": i_mse, "I_MAE": i_mae, "R_MSE": r_mse, "R_MAE": r_mae}

    best = min(metrics, key=lambda m: metrics[m]["I_MSE"] + metrics[m]["R_MSE"]) if metrics else None
    return {"metrics": metrics, "best_model": best, "notes": notes}


def write_model_comparison(path, comparison):
    """Write MSE and MAE per model to results/model_comparison.txt."""
    lines = ["MODEL PREDICTION ERROR COMPARISON", "=" * 60,
             "Errors are computed over the observed I (infectious) and R (removed) series.", ""]
    header = f"{'Model':<22}{'I_MSE':>16}{'I_MAE':>14}{'R_MSE':>16}{'R_MAE':>14}"
    lines.append(header)
    lines.append("-" * len(header))
    for name, m in comparison["metrics"].items():
        lines.append(f"{name:<22}{m['I_MSE']:>16.4f}{m['I_MAE']:>14.4f}"
                     f"{m['R_MSE']:>16.4f}{m['R_MAE']:>14.4f}")
    lines.append("")
    lines.append(f"Best model (lowest I_MSE + R_MSE): {comparison['best_model']}")
    for note in comparison.get("notes", []):
        lines.append(f"Note: {note}")
    return write_text(path, lines)


def compare_latent_infectiousness(base_config, levels=(0.0, 0.5, 1.0)):
    """Run SEIR with several levels of infectiousness during the latent period."""
    rows = []
    for level in levels:
        cfg = dict(base_config)
        cfg["latent_infectiousness"] = level
        rows.append({"latent_infectiousness": level, **_seir_metrics(cfg)})
    return rows


def write_latent_comparison(path, rows):
    """Write the latent-period comparison and relative changes against k = 0."""
    base = rows[0]
    lines = ["LATENT PERIOD INFECTIOUSNESS COMPARISON (SEIR)", "=" * 60,
             "k = infectiousness of exposed individuals relative to infectious ones.", ""]
    header = f"{'k':>6}{'peak_I':>14}{'peak_day':>10}{'final_size':>14}{'change_final_%':>16}"
    lines.append(header)
    lines.append("-" * len(header))
    for row in rows:
        change = 0.0
        if base["final_size"] != 0:
            change = 100.0 * (row["final_size"] - base["final_size"]) / base["final_size"]
        lines.append(f"{row['latent_infectiousness']:>6.2f}{row['peak_infected']:>14.2f}"
                     f"{row['peak_day']:>10d}{row['final_size']:>14.2f}{change:>16.2f}")
    lines.append("")
    lines.append("Models without infectiousness in the latent period (k=0) are the standard SEIR.")
    return write_text(path, lines)
