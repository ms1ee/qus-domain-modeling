"""Model prediction error analysis, parameter sensitivity and latent-period comparison."""

from __future__ import annotations

import csv
import logging
import math
import os
from typing import Dict, List, Optional, Tuple

import numpy as np

from models.base import merge_config
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")
RELATIVE_CHANGES = (-0.2, -0.1, 0.1, 0.2)
INDEX_STEP = 0.1  # central difference uses +/-10 %


def prediction_errors(observed, predicted) -> Tuple[float, float]:
    """Return (MSE, MAE) between observed and predicted arrays, ignoring non-finite pairs."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: observed {obs.shape} vs predicted {pred.shape}")
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not mask.any():
        raise ValueError("no finite observation/prediction pairs")
    diff = pred[mask] - obs[mask]
    return float(np.mean(diff ** 2)), float(np.mean(np.abs(diff)))


def compare_models(fits: Dict[str, dict], output_path: str) -> Dict[str, dict]:
    """Compute MSE and MAE for each fitted model and write model_comparison.txt."""
    metrics: Dict[str, dict] = {}
    for name, fit in fits.items():
        if not fit.get("success"):
            metrics[name] = {"mse_I": math.nan, "mae_I": math.nan, "mse_R": math.nan, "mae_R": math.nan}
            continue
        mse_i, mae_i = prediction_errors(fit["observed"]["I"], fit["predictions"]["I"])
        entry = {"mse_I": mse_i, "mae_I": mae_i, "mse_R": math.nan, "mae_R": math.nan}
        if fit["predictions"].get("R") is not None:
            entry["mse_R"], entry["mae_R"] = prediction_errors(fit["observed"]["R"], fit["predictions"]["R"])
        metrics[name] = entry

    finite = {k: v["mse_I"] for k, v in metrics.items() if math.isfinite(v["mse_I"])}
    best = min(finite, key=finite.get) if finite else None

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    lines = [
        "Model prediction error comparison (in-sample fit to real data)",
        "Metrics on infectious count I (all models) and removed count R (SIR/SEIR).",
        "",
        f"{'model':<8s}{'MSE(I)':>16s}{'MAE(I)':>16s}{'MSE(R)':>16s}{'MAE(R)':>16s}",
    ]
    for name, m in metrics.items():
        lines.append(
            f"{name:<8s}{m['mse_I']:>16.4f}{m['mae_I']:>16.4f}{m['mse_R']:>16.4f}{m['mae_R']:>16.4f}"
        )
    lines.append("")
    lines.append(f"Best model by MSE(I): {best if best else 'none (all fits failed)'}")
    with open(output_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return {"metrics": metrics, "best_model": best}


def seir_outcomes(config: dict) -> Dict[str, float]:
    """Run the SEIR model and summarise peak and final-size outcomes."""
    model = SEIRModel(config)
    result = model.run_simulation()
    infectious = result["I"]
    peak_index = int(np.argmax(infectious))
    return {
        "peak_infectious": float(infectious[peak_index]),
        "peak_day": float(result["time"][peak_index]),
        "final_recovered": float(result["R"][-1]),
        "final_size_fraction": float(result["R"][-1] / model.N),
        "R0_basic": float(result["R0_basic"]),
    }


def run_sensitivity_analysis(csv_path: str, summary_path: str, base_config: Optional[dict] = None) -> dict:
    """Vary each SEIR parameter by -20 %, -10 %, +10 %, +20 % and record outcomes.

    Writes all runs to csv_path and a normalised sensitivity index
    S = (dY / Y0) / (dp / p0) (central difference over +/-10 %) to summary_path.
    """
    base = merge_config(SEIR_DEFAULTS, base_config)
    baseline = seir_outcomes(base)
    rows: List[dict] = [
        {"parameter": "baseline", "relative_change": 0.0, "value": "", **baseline}
    ]
    by_key: Dict[Tuple[str, float], dict] = {}
    for param in SENSITIVITY_PARAMETERS:
        for rel in RELATIVE_CHANGES:
            cfg = dict(base)
            cfg[param] = float(base[param]) * (1.0 + rel)
            outcome = seir_outcomes(cfg)
            row = {"parameter": param, "relative_change": rel, "value": cfg[param], **outcome}
            rows.append(row)
            by_key[(param, round(rel, 6))] = row

    os.makedirs(os.path.dirname(os.path.abspath(csv_path)), exist_ok=True)
    fieldnames = [
        "parameter",
        "relative_change",
        "value",
        "peak_infectious",
        "peak_day",
        "final_recovered",
        "final_size_fraction",
        "R0_basic",
    ]
    with open(csv_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row[k] for k in fieldnames})

    indices: Dict[str, Dict[str, float]] = {}
    for param in SENSITIVITY_PARAMETERS:
        plus = by_key[(param, 0.1)]
        minus = by_key[(param, -0.1)]
        indices[param] = {}
        for metric in ("peak_infectious", "final_recovered"):
            y0 = baseline[metric]
            if y0 == 0:
                indices[param][metric] = math.nan
            else:
                indices[param][metric] = ((plus[metric] - minus[metric]) / y0) / (2 * INDEX_STEP)

    ranking = sorted(SENSITIVITY_PARAMETERS, key=lambda p: -abs(indices[p]["peak_infectious"]) if math.isfinite(indices[p]["peak_infectious"]) else 0.0)
    lines = [
        "Sensitivity analysis summary (SEIR model)",
        f"Variations: {', '.join(f'{int(r * 100):+d}%' for r in RELATIVE_CHANGES)}",
        "",
        "Baseline outcomes:",
        f"  peak infectious: {baseline['peak_infectious']:.2f} at day {baseline['peak_day']:.1f}",
        f"  final recovered: {baseline['final_recovered']:.2f} ({baseline['final_size_fraction']:.2%} of N)",
        f"  basic reproduction number: {baseline['R0_basic']:.4f}",
        "",
        "Normalised sensitivity indices (|S| larger = more influential):",
        f"{'parameter':<10s}{'S(peak I)':>14s}{'S(final R)':>14s}",
    ]
    for param in ranking:
        lines.append(
            f"{param:<10s}{indices[param]['peak_infectious']:>14.4f}{indices[param]['final_recovered']:>14.4f}"
        )
    lines.append("")
    lines.append(f"Most influential parameter on peak infections: {ranking[0]}")
    os.makedirs(os.path.dirname(os.path.abspath(summary_path)), exist_ok=True)
    with open(summary_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return {"baseline": baseline, "indices": indices, "ranking": ranking}


def run_latent_period_comparison(output_path: str, base_config: Optional[dict] = None, latent_infectivity: float = 0.5) -> dict:
    """Compare SEIR outcomes with (c = latent_infectivity) and without (c = 0) latent-period infectiousness."""
    base = merge_config(SEIR_DEFAULTS, base_config)
    without = seir_outcomes(dict(base, latent_infectivity=0.0))
    with_latent = seir_outcomes(dict(base, latent_infectivity=latent_infectivity))
    lines = [
        "Latent-period infectiousness comparison (SEIR model)",
        f"Infectiousness factor during latent period: without = 0.0, with = {latent_infectivity}",
        "",
        f"{'quantity':<24s}{'without':>16s}{'with':>16s}{'difference':>16s}",
    ]
    for key, label in (
        ("R0_basic", "basic R0"),
        ("peak_infectious", "peak infectious"),
        ("peak_day", "peak day"),
        ("final_recovered", "final recovered"),
        ("final_size_fraction", "final size fraction"),
    ):
        a, b = without[key], with_latent[key]
        lines.append(f"{label:<24s}{a:>16.4f}{b:>16.4f}{b - a:>16.4f}")
    lines.append("")
    more = "larger" if with_latent["peak_infectious"] > without["peak_infectious"] else "smaller"
    lines.append(
        f"Conclusion: allowing latent-period infectiousness gives a {more} infectious peak "
        f"and changes R0 from {without['R0_basic']:.3f} to {with_latent['R0_basic']:.3f}."
    )
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return {"without": without, "with": with_latent}
