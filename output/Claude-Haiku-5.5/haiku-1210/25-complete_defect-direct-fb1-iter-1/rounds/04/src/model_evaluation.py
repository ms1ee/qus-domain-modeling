"""Sensitivity analysis, prediction-error metrics and latent-period comparison."""

from __future__ import annotations

from pathlib import Path
from typing import Mapping

import numpy as np
import pandas as pd

from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel
from validation import merge_config

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma")
RELATIVE_CHANGES = (-0.2, -0.1, 0.1, 0.2)
LATENT_LEVELS = (0.0, 0.5, 1.0)


def _seir_metrics(config: dict) -> dict:
    """Run an SEIR simulation and summarise its epidemic curve."""
    model = SEIRModel(config)
    res = model.run_simulation()
    infected = res["I"]
    peak_idx = int(np.argmax(infected))
    return {
        "R0_basic": float(res["R0_basic"]),
        "peak_infected": float(infected[peak_idx]),
        "peak_day": peak_idx,
        "final_size": float((model.N - res["S"][-1]) / model.N),
    }


# ----------------------------------------------------------- sensitivity
def sensitivity_analysis(
    base_config: Mapping | None = None,
    parameters=SENSITIVITY_PARAMETERS,
    relative_changes=RELATIVE_CHANGES,
) -> pd.DataFrame:
    """Vary each parameter by the given relative changes and record outcomes."""
    base = merge_config(SEIR_DEFAULTS, base_config)
    rows = [
        {
            "parameter": "baseline",
            "relative_change": 0.0,
            "parameter_value": np.nan,
            **_seir_metrics(base),
        }
    ]
    for name in parameters:
        if name not in base:
            raise ValueError(f"unknown parameter for sensitivity analysis: {name}")
        base_value = float(base[name])
        for change in relative_changes:
            cfg = dict(base)
            cfg[name] = base_value * (1.0 + change)
            rows.append(
                {
                    "parameter": name,
                    "relative_change": float(change),
                    "parameter_value": cfg[name],
                    **_seir_metrics(cfg),
                }
            )
    columns = [
        "parameter",
        "relative_change",
        "parameter_value",
        "R0_basic",
        "peak_infected",
        "peak_day",
        "final_size",
    ]
    return pd.DataFrame(rows)[columns]


def write_sensitivity_summary(df: pd.DataFrame, path) -> Path:
    """Write elasticities of peak infection with respect to each parameter."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    base_row = df[df["parameter"] == "baseline"].iloc[0]
    base_peak = float(base_row["peak_infected"])
    lines = [
        "Sensitivity analysis summary (SEIR model)",
        "=" * 60,
        f"Baseline R0 (beta/gamma) = {float(base_row['R0_basic']):.4f}",
        f"Baseline peak infected = {base_peak:.2f} (day {int(base_row['peak_day'])})",
        f"Baseline final size = {float(base_row['final_size']):.4f}",
        "",
        "Elasticity = (relative change in peak infected) / (relative change in parameter),",
        "estimated from the +10% and -10% perturbations.",
        "",
    ]
    for name in SENSITIVITY_PARAMETERS:
        sub = df[df["parameter"] == name]
        up = sub[np.isclose(sub["relative_change"], 0.1)]
        down = sub[np.isclose(sub["relative_change"], -0.1)]
        if up.empty or down.empty or base_peak <= 0:
            lines.append(f"  {name}: insufficient data")
            continue
        elasticity = (
            float(up["peak_infected"].iloc[0]) - float(down["peak_infected"].iloc[0])
        ) / (0.2 * base_peak)
        lines.append(
            f"  {name}: elasticity of peak infected = {elasticity:.4f}; "
            f"+10% -> peak {float(up['peak_infected'].iloc[0]):.2f}, "
            f"-10% -> peak {float(down['peak_infected'].iloc[0]):.2f}"
        )
    try:
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError as exc:
        raise OSError(f"cannot write {path}: {exc}") from exc
    return path


def write_sensitivity_csv(df: pd.DataFrame, path) -> Path:
    """Save the sensitivity table as CSV."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        df.to_csv(path, index=False)
    except OSError as exc:
        raise OSError(f"cannot write {path}: {exc}") from exc
    return path


# ------------------------------------------------------ prediction errors
def prediction_error_metrics(observed, predicted) -> dict:
    """Mean squared error and mean absolute error between two series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: observed {obs.shape}, predicted {pred.shape}")
    if obs.size == 0:
        raise ValueError("cannot compute metrics on empty series")
    if not (np.all(np.isfinite(obs)) and np.all(np.isfinite(pred))):
        raise ValueError("series contain non-finite values")
    err = pred - obs
    return {
        "MSE": float(np.mean(err ** 2)),
        "MAE": float(np.mean(np.abs(err))),
    }


def compare_models(
    observed: Mapping[str, np.ndarray],
    predictions: Mapping[str, Mapping[str, np.ndarray]],
) -> dict:
    """Compute MSE and MAE for every model and every observed variable."""
    result: dict[str, dict[str, float]] = {}
    for model_name, preds in predictions.items():
        metrics: dict[str, float] = {}
        for var, obs in observed.items():
            if var not in preds:
                continue
            m = prediction_error_metrics(obs, preds[var])
            metrics[f"{var}_MSE"] = m["MSE"]
            metrics[f"{var}_MAE"] = m["MAE"]
        result[model_name] = metrics
    return result


def best_model_by(comparison: Mapping[str, Mapping[str, float]], metric: str) -> str | None:
    """Return the model with the smallest value of ``metric``."""
    candidates = {k: v[metric] for k, v in comparison.items() if metric in v}
    if not candidates:
        return None
    return min(candidates, key=candidates.get)


def write_model_comparison(comparison: Mapping[str, Mapping[str, float]], path) -> Path:
    """Write prediction-error metrics for each model."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Model prediction accuracy comparison", "=" * 60, ""]
    for model_name, metrics in comparison.items():
        lines.append(f"Model: {model_name}")
        for key, value in metrics.items():
            lines.append(f"  {key} = {value:.4f}")
        lines.append("")
    for metric in ("I_MSE", "I_MAE", "R_MSE", "R_MAE"):
        best = best_model_by(comparison, metric)
        if best is not None:
            lines.append(f"Best model by {metric}: {best}")
    try:
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError as exc:
        raise OSError(f"cannot write {path}: {exc}") from exc
    return path


# ------------------------------------------------------- latent period
def latent_period_comparison(
    base_config: Mapping | None = None,
    levels=LATENT_LEVELS,
) -> list[dict]:
    """Compare SEIR outcomes for different infectiousness during incubation.

    A level of 0 means exposed individuals are not infectious (standard SEIR);
    1 means they are as infectious as symptomatic individuals.
    """
    base = merge_config(SEIR_DEFAULTS, base_config)
    rows = []
    for level in levels:
        cfg = dict(base, latent_infectivity=float(level))
        metrics = _seir_metrics(cfg)
        if level == 0:
            label = "without incubation-period infectiousness"
        elif level == 1:
            label = "with full incubation-period infectiousness"
        else:
            label = f"with partial incubation-period infectiousness ({level:g})"
        rows.append({"latent_infectivity": float(level), "label": label, **metrics})
    return rows


def write_latent_period_comparison(rows: list[dict], path) -> Path:
    """Write the latent-period comparison table."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Latent (incubation) period infectiousness comparison", "=" * 60, ""]
    baseline = rows[0] if rows else None
    for row in rows:
        lines.append(f"Latent infectivity = {row['latent_infectivity']:g} ({row['label']})")
        lines.append(f"  R0 (beta/gamma) = {row['R0_basic']:.4f}")
        lines.append(f"  peak infected = {row['peak_infected']:.2f} at day {row['peak_day']}")
        lines.append(f"  final epidemic size = {row['final_size']:.4f}")
        if baseline is not None and row is not baseline and baseline["peak_infected"] > 0:
            change = (row["peak_infected"] - baseline["peak_infected"]) / baseline["peak_infected"]
            lines.append(f"  change in peak vs. baseline = {100 * change:+.2f}%")
        lines.append("")
    try:
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError as exc:
        raise OSError(f"cannot write {path}: {exc}") from exc
    return path
