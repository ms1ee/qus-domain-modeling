"""Model evaluation: prediction errors, sensitivity and latent-period studies."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from models.base_model import merge_config

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")
PERTURBATION_RATIOS = (-0.2, -0.1, 0.1, 0.2)
LATENT_INFECTIOUSNESS_LEVELS = (0.0, 0.5, 1.0)


def prediction_errors(observed, predicted) -> Dict[str, float]:
    """Mean squared error and mean absolute error between two series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: observed {obs.shape} vs predicted {pred.shape}")
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not mask.any():
        raise ValueError("no finite observation/prediction pairs to compare")
    diff = pred[mask] - obs[mask]
    return {"mse": float(np.mean(diff ** 2)), "mae": float(np.mean(np.abs(diff)))}


def _error_row(name: str, i_obs, r_obs, i_pred, r_pred) -> Dict[str, object]:
    err_i = prediction_errors(i_obs, i_pred)
    err_r = prediction_errors(r_obs, r_pred)
    return {
        "model": name,
        "mse_I": err_i["mse"], "mae_I": err_i["mae"],
        "mse_R": err_r["mse"], "mae_R": err_r["mae"],
        "mse_total": (err_i["mse"] + err_r["mse"]) / 2.0,
        "mae_total": (err_i["mae"] + err_r["mae"]) / 2.0,
    }


def compare_models(processed: pd.DataFrame, population: float, fits: Mapping[str, Mapping]) -> List[Dict[str, object]]:
    """Simulate each fitted model from the observed initial state and compare predictions.

    Returns one row per model with MSE and MAE for I and R.
    """
    i_obs = processed["I"].to_numpy(dtype=float)
    r_obs = processed["R"].to_numpy(dtype=float)
    n_days = i_obs.size
    if n_days < 2:
        raise ValueError("at least two observations are required")
    n_pop = float(population)
    i0 = max(float(i_obs[0]), 1.0)
    r0 = max(float(r_obs[0]), 0.0)
    s0 = n_pop - i0 - r0
    days = n_days - 1
    rows: List[Dict[str, object]] = []

    if "SIR" in fits:
        p = fits["SIR"]["parameters"]
        model = SIRModel({
            "N": n_pop, "beta": p["beta"], "gamma": p["gamma"],
            "S0": s0, "I0": i0, "R0": r0, "days": days, "dt": 0.1,
        })
        res = model.run_simulation()
        rows.append(_error_row("SIR", i_obs, r_obs, res["I"][:n_days], res["R"][:n_days]))

    if "SEIR" in fits:
        p = fits["SEIR"]["parameters"]
        r_contact = fits["SEIR"]["fixed_parameters"]["r"]
        model = SEIRModel({
            "N": n_pop, "beta": p["beta"], "sigma": p["sigma"], "gamma": p["gamma"],
            "r": r_contact, "S0": s0, "E0": 0.0, "I0": i0, "R0": r0,
            "days": days, "dt": 0.1,
        })
        res = model.run_simulation()
        rows.append(_error_row("SEIR", i_obs, r_obs, res["I"][:n_days], res["R"][:n_days]))
    return rows


def write_model_comparison(rows: Sequence[Mapping], path) -> Path:
    """Write the prediction-error table and the comparison conclusion."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Model prediction accuracy comparison (Hubei Province COVID-19 data)",
        "=" * 70,
        f"{'Model':<8}{'MSE(I)':>14}{'MAE(I)':>12}{'MSE(R)':>14}{'MAE(R)':>12}{'MSE(avg)':>14}",
    ]
    for row in rows:
        lines.append(
            f"{row['model']:<8}{row['mse_I']:>14.2f}{row['mae_I']:>12.2f}"
            f"{row['mse_R']:>14.2f}{row['mae_R']:>12.2f}{row['mse_total']:>14.2f}"
        )
    if rows:
        best = min(rows, key=lambda r: r["mse_total"])
        lines.append("")
        lines.append(
            f"Conclusion: {best['model']} has the lowest average MSE ({best['mse_total']:.2f}) "
            f"and is the most accurate of the compared models on this dataset."
        )
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def _seir_metrics(config: Mapping) -> Dict[str, float]:
    model = SEIRModel(dict(config))
    res = model.run_simulation()
    infectious = res["I"]
    peak_index = int(np.argmax(infectious))
    return {
        "peak_infectious": float(infectious[peak_index]),
        "peak_day": float(peak_index),
        "final_recovered": float(res["R"][-1]),
        "epidemic_size": float(model.N - res["S"][-1]),
        "R0_basic": float(res["R0_basic"]),
    }


def sensitivity_analysis(
    base_config: Optional[Mapping] = None,
    ratios: Sequence[float] = PERTURBATION_RATIOS,
    parameters: Sequence[str] = SENSITIVITY_PARAMETERS,
) -> Tuple[pd.DataFrame, Dict[str, float]]:
    """One-at-a-time sensitivity of the SEIR peak and final size to parameter changes.

    output_impact is the relative change of the peak infectious count compared
    with the baseline run.
    """
    base = merge_config(SEIR_DEFAULTS, base_config)
    base_metrics = _seir_metrics(base)
    rows = []
    for name in parameters:
        for ratio in ratios:
            cfg = dict(base)
            cfg[name] = float(base[name]) * (1.0 + ratio)
            metrics = _seir_metrics(cfg)
            peak_impact = (metrics["peak_infectious"] - base_metrics["peak_infectious"]) / base_metrics["peak_infectious"]
            size_impact = (metrics["epidemic_size"] - base_metrics["epidemic_size"]) / base_metrics["epidemic_size"]
            rows.append({
                "parameter": name,
                "perturbation_ratio": ratio,
                "base_value": float(base[name]),
                "perturbed_value": float(cfg[name]),
                "R0_basic": metrics["R0_basic"],
                "peak_infectious": metrics["peak_infectious"],
                "peak_day": metrics["peak_day"],
                "final_recovered": metrics["final_recovered"],
                "epidemic_size": metrics["epidemic_size"],
                "output_impact": peak_impact,
                "epidemic_size_impact": size_impact,
            })
    return pd.DataFrame(rows), base_metrics


def write_sensitivity_csv(df: pd.DataFrame, path) -> Path:
    """Write the sensitivity table as CSV."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False, float_format="%.6g")
    return out


def write_sensitivity_summary(df: pd.DataFrame, base_metrics: Mapping, path) -> Path:
    """Summarise the sensitivity ranking (largest absolute peak impact first)."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    ranking = (
        df.assign(abs_impact=df["output_impact"].abs())
        .groupby("parameter")["abs_impact"].max()
        .sort_values(ascending=False)
    )
    lines = [
        "Sensitivity analysis summary (SEIR model, +/-10% and +/-20% perturbations)",
        "=" * 72,
        f"Baseline peak infectious count: {base_metrics['peak_infectious']:.2f} "
        f"(day {base_metrics['peak_day']:.0f})",
        f"Baseline basic reproduction number R0: {base_metrics['R0_basic']:.3f}",
        f"Baseline epidemic size: {base_metrics['epidemic_size']:.2f}",
        "",
        "Parameter ranking by maximum absolute relative change of the peak:",
    ]
    for rank, (name, impact) in enumerate(ranking.items(), start=1):
        lines.append(f"  {rank}. {name}: max |impact| = {impact * 100:.2f}%")
    most = ranking.index[0] if len(ranking) else "n/a"
    lines.append("")
    lines.append(f"Most influential parameter: {most}.")
    lines.append("Larger transmission (beta, r) raises the peak; larger recovery (gamma) or")
    lines.append("incubation rate (sigma) lowers it, consistent with R0 = beta*r/gamma.")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def latent_period_comparison(
    base_config: Optional[Mapping] = None,
    infectiousness_levels: Sequence[float] = LATENT_INFECTIOUSNESS_LEVELS,
) -> List[Dict[str, object]]:
    """Compare SEIR outcomes with different infectiousness during the incubation period.

    Level 0 is the standard model (exposed individuals do not transmit); larger
    levels let exposed individuals transmit with that relative weight.
    """
    base = merge_config(SEIR_DEFAULTS, base_config)
    rows = []
    for level in infectiousness_levels:
        cfg = dict(base)
        cfg["exposed_infectiousness"] = float(level)
        metrics = _seir_metrics(cfg)
        label = "without incubation-period infectiousness" if level == 0 else (
            f"with incubation-period infectiousness (weight {level:g})"
        )
        rows.append({"label": label, "exposed_infectiousness": float(level), **metrics})
    return rows


def write_latent_period_comparison(rows: Sequence[Mapping], path) -> Path:
    """Write the latent-period (incubation infectiousness) comparison."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Latent-period infectiousness comparison (SEIR model)",
        "=" * 72,
        f"{'Scenario':<58}{'Peak I':>10}{'Peak day':>10}{'Final R':>12}",
    ]
    for row in rows:
        lines.append(
            f"{row['label']:<58}{row['peak_infectious']:>10.1f}"
            f"{row['peak_day']:>10.0f}{row['final_recovered']:>12.1f}"
        )
    if rows:
        base = rows[0]
        for row in rows[1:]:
            delta = row["peak_infectious"] - base["peak_infectious"]
            lines.append(
                f"Change in peak vs. standard model at weight {row['exposed_infectiousness']:g}: {delta:+.1f}"
            )
        lines.append("")
        lines.append(
            "Allowing transmission during the incubation period raises the peak and the epidemic size,"
        )
        lines.append("so ignoring latent infectiousness can underestimate the outbreak burden.")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out
