"""Model evaluation: prediction error metrics, sensitivity analysis and
comparison of models with and without infectiousness during incubation."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")


def mse(observed, predicted) -> float:
    """Mean squared error."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    return float(np.mean((obs - pred) ** 2))


def mae(observed, predicted) -> float:
    """Mean absolute error."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    return float(np.mean(np.abs(obs - pred)))


def predict_fitted_models(estimates: dict, N: float, E0: float, I0: float,
                          R0: float, days: int) -> Dict[str, np.ndarray]:
    """Simulate SI, SIR and SEIR with fitted parameters; returns predicted I."""
    predictions: Dict[str, np.ndarray] = {}
    days = int(days)
    if "params" in estimates.get("SI", {}):
        p = estimates["SI"]["params"]
        try:
            model = SIModel({"N": N, "beta": p["beta_eff"], "r": 1.0,
                             "S0": N - I0, "I0": I0, "days": days, "dt": 1.0})
            predictions["SI"] = model.run_simulation()["I"]
        except ValueError as exc:
            logger.warning("SI prediction skipped: %s", exc)
    if "params" in estimates.get("SIR", {}):
        p = estimates["SIR"]["params"]
        try:
            model = SIRModel({"N": N, "beta": p["beta"], "gamma": p["gamma"],
                              "S0": N - I0 - R0, "I0": I0, "R0": R0,
                              "days": days, "dt": 1.0})
            predictions["SIR"] = model.run_simulation()["I"]
        except ValueError as exc:
            logger.warning("SIR prediction skipped: %s", exc)
    if "params" in estimates.get("SEIR", {}):
        p = estimates["SEIR"]["params"]
        try:
            model = SEIRModel({"N": N, "beta": p["beta_eff"], "r": 1.0,
                               "sigma": p["sigma"], "gamma": p["gamma"],
                               "S0": N - E0 - I0 - R0, "E0": E0, "I0": I0,
                               "R0": R0, "days": days, "dt": 1.0})
            predictions["SEIR"] = model.run_simulation()["I"]
        except ValueError as exc:
            logger.warning("SEIR prediction skipped: %s", exc)
    return predictions


def compare_predictions(observed_I, predictions: Dict[str, np.ndarray], path) -> dict:
    """Compute MSE / MAE / RMSE for each model and write model_comparison.txt."""
    obs = np.asarray(observed_I, dtype=float)
    rows = {}
    for name, pred in predictions.items():
        n = min(len(obs), len(pred))
        rows[name] = {"MSE": mse(obs[:n], pred[:n]), "MAE": mae(obs[:n], pred[:n])}
        rows[name]["RMSE"] = float(np.sqrt(rows[name]["MSE"]))
    best = min(rows, key=lambda k: rows[k]["MSE"]) if rows else None
    lines = ["Model prediction comparison (observed vs predicted active infections I)",
             f"Observations: {len(obs)} days", "",
             f"{'Model':<8}{'MSE':>16}{'MAE':>16}{'RMSE':>16}"]
    for name, m in rows.items():
        lines.append(f"{name:<8}{m['MSE']:>16.4f}{m['MAE']:>16.4f}{m['RMSE']:>16.4f}")
    lines.append("")
    lines.append(f"Best model (lowest MSE): {best}" if best else "No predictions available")
    _write_text(path, lines)
    return {"metrics": rows, "best": best}


def run_scenario_metrics(config: dict) -> dict:
    """Run SEIR with ``config`` and return peak, peak day, final size and R0."""
    model = SEIRModel(config)
    out = model.run_simulation()
    infected = out["I"]
    peak_idx = int(np.argmax(infected))
    return {
        "peak_I": float(infected[peak_idx]),
        "peak_day": int(out["time"][peak_idx]),
        "final_size": float(out["R"][-1]) / float(model.N),
        "R0": out["R0_basic"],
    }


def sensitivity_analysis(base: dict, csv_path, summary_path,
                         factors: Sequence[float] = (0.8, 0.9, 1.0, 1.1, 1.2)) -> dict:
    """Perturb each SEIR parameter by the given factors and record outcomes.

    Writes the full table to ``csv_path`` and elasticities to ``summary_path``.
    Elasticity = relative change of the output per relative change of the input,
    estimated between the smallest and largest factor.
    """
    ref = SEIRModel(base)
    values = {"beta": ref.beta, "sigma": ref.sigma, "gamma": ref.gamma, "r": ref.r}
    factor_list = sorted(set(float(f) for f in factors) | {1.0})
    rows = []
    for param in SENSITIVITY_PARAMETERS:
        for factor in factor_list:
            cfg = {**base, param: values[param] * factor}
            metrics = run_scenario_metrics(cfg)
            rows.append({"parameter": param, "factor": factor,
                         "value": values[param] * factor, **metrics})
    table = pd.DataFrame(rows)
    csv_path = Path(csv_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(csv_path, index=False)

    lo, hi = factor_list[0], factor_list[-1]
    elasticities = {}
    for param in SENSITIVITY_PARAMETERS:
        sub = table[table["parameter"] == param]
        base_row = sub[sub["factor"] == 1.0].iloc[0]
        lo_row = sub[sub["factor"] == lo].iloc[0]
        hi_row = sub[sub["factor"] == hi].iloc[0]
        span = hi - lo
        entry = {}
        for metric in ("peak_I", "final_size"):
            denom = float(base_row[metric])
            if abs(denom) < 1e-12 or span == 0:
                entry[metric] = float("nan")
            else:
                entry[metric] = ((float(hi_row[metric]) - float(lo_row[metric])) / denom) / span
        elasticities[param] = entry
    lines = ["Sensitivity analysis summary (SEIR model)",
             f"Factors applied: {factor_list}",
             f"Base R0 = {ref.R0_basic:.4f}", "",
             "Elasticities (relative output change per relative input change):"]
    for param, entry in elasticities.items():
        lines.append(f"  {param}: peak_I = {entry['peak_I']:.4f}, "
                     f"final_size = {entry['final_size']:.4f}")
    ranked = sorted(elasticities, key=lambda p: abs(elasticities[p]["peak_I"])
                    if np.isfinite(elasticities[p]["peak_I"]) else 0.0, reverse=True)
    lines.append("")
    lines.append("Most influential parameter on peak infections: " +
                 (ranked[0] if ranked else "n/a"))
    _write_text(summary_path, lines)
    return elasticities


def latent_period_comparison(base: dict, out_path,
                             latent_levels: Sequence[float] = (0.0, 1.0)) -> dict:
    """Compare SEIR without (0) and with infectiousness during incubation.

    ``latent_levels`` are relative infectiousness of exposed individuals.
    """
    results = {}
    for level in latent_levels:
        cfg = {**base, "latent_infectiousness": float(level)}
        results[float(level)] = run_scenario_metrics(cfg)
    lines = ["Latent-period infectiousness comparison (SEIR model)", ""]
    lines.append(f"{'Latent infectiousness':<24}{'R0':>10}{'Peak I':>14}"
                 f"{'Peak day':>12}{'Final size':>14}")
    for level, m in results.items():
        lines.append(f"{level:<24.2f}{m['R0']:>10.4f}{m['peak_I']:>14.2f}"
                     f"{m['peak_day']:>12d}{m['final_size']:>14.4f}")
    if len(results) >= 2:
        keys = list(results)
        a, b = results[keys[0]], results[keys[-1]]
        lines.append("")
        lines.append(f"Change in peak infections when exposed individuals are infectious: "
                     f"{b['peak_I'] - a['peak_I']:+.2f}")
        lines.append(f"Change in final size: {b['final_size'] - a['final_size']:+.4f}")
    _write_text(out_path, lines)
    return results


def _write_text(path, lines) -> Path:
    """Write text lines to ``path``, creating parent directories."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(str(line) for line in lines) + "\n", encoding="utf-8")
    return path
