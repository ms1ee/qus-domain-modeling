"""Model evaluation: prediction errors, sensitivity and latent-period studies."""

from __future__ import annotations

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel


def error_metrics(observed, predicted) -> dict:
    """Compute MSE, RMSE and MAE between observed and predicted series.

    Non-finite pairs are ignored; series of different length are truncated
    to the shorter length.

    Raises:
        ValueError: If no valid pair remains.
    """
    obs = np.asarray(observed, dtype=float).ravel()
    pred = np.asarray(predicted, dtype=float).ravel()
    n = min(len(obs), len(pred))
    obs, pred = obs[:n], pred[:n]
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not mask.any():
        raise ValueError("no valid observed/predicted pairs")
    err = pred[mask] - obs[mask]
    return {
        "mse": float(np.mean(err ** 2)),
        "rmse": float(np.sqrt(np.mean(err ** 2))),
        "mae": float(np.mean(np.abs(err))),
        "n": int(mask.sum()),
    }


def compare_models(observed, predictions: dict) -> list:
    """Compare models by prediction error, best (lowest MSE) first.

    Args:
        observed: Observed series.
        predictions: dict mapping model name to predicted series.

    Returns:
        List of dicts with keys "model", "mse", "rmse", "mae", "n".
    """
    rows = []
    for name, pred in predictions.items():
        metrics = error_metrics(observed, pred)
        rows.append({"model": name, **metrics})
    rows.sort(key=lambda row: row["mse"])
    return rows


def summarize_epidemic(result: dict, population: float) -> dict:
    """Summarise an SEIR trajectory: peak, peak day and final size."""
    infectious = np.asarray(result["I"], dtype=float)
    peak_idx = int(np.argmax(infectious))
    return {
        "peak_infectious": float(infectious[peak_idx]),
        "peak_day": float(result["time"][peak_idx]),
        "final_size": float(population - result["S"][-1]),
        "final_recovered": float(result["R"][-1]),
    }


def _pct_change(new, base):
    """Relative change in percent, NaN when the base is zero."""
    if base == 0:
        return float("nan")
    return 100.0 * (new - base) / base


def sensitivity_analysis(base_config: dict, parameters,
                         relative_changes) -> pd.DataFrame:
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter is multiplied by (1 + c) for every relative change c.
    The sensitivity index is the relative change of the output divided by c.

    Args:
        base_config: SEIR configuration (parameter values are read from it).
        parameters: Names of the parameters to perturb (e.g. "beta").
        relative_changes: Iterable of non-zero relative changes, e.g. -0.2.

    Returns:
        DataFrame with one row per (parameter, change).

    Raises:
        ValueError: If a parameter is unknown or has a zero base value.
    """
    base_model = SEIRModel(base_config)
    base_res = base_model.run_simulation()
    base_metrics = summarize_epidemic(base_res, base_model.N)
    merged = base_model.config

    rows = []
    for param in parameters:
        if param not in merged:
            raise ValueError(f"unknown parameter '{param}'")
        base_value = float(merged[param])
        if base_value == 0:
            raise ValueError(f"parameter '{param}' has a zero base value")
        for change in relative_changes:
            if change == 0:
                raise ValueError("relative changes must be non-zero")
            cfg = dict(merged)
            cfg[param] = base_value * (1.0 + change)
            model = SEIRModel(cfg)
            metrics = summarize_epidemic(model.run_simulation(), model.N)
            peak_pct = _pct_change(metrics["peak_infectious"],
                                   base_metrics["peak_infectious"])
            final_pct = _pct_change(metrics["final_size"],
                                    base_metrics["final_size"])
            rows.append({
                "parameter": param,
                "base_value": base_value,
                "relative_change": float(change),
                "value": cfg[param],
                "peak_infectious": metrics["peak_infectious"],
                "peak_day": metrics["peak_day"],
                "final_size": metrics["final_size"],
                "final_recovered": metrics["final_recovered"],
                "peak_change_pct": peak_pct,
                "final_size_change_pct": final_pct,
                "peak_index": peak_pct / (100.0 * change),
                "final_size_index": final_pct / (100.0 * change),
            })
    return pd.DataFrame(rows)


def summarize_sensitivity(df: pd.DataFrame) -> list:
    """Return text lines ranking parameters by mean |final-size index|."""
    lines = ["Sensitivity analysis summary (SEIR model)",
             "Index = relative change of output / relative change of input.",
             ""]
    if df.empty:
        lines.append("No sensitivity results available.")
        return lines
    ranking = (df.assign(abs_index=df["final_size_index"].abs())
               .groupby("parameter")["abs_index"].mean()
               .sort_values(ascending=False))
    lines.append("Parameters ranked by mean |final size index|:")
    for rank, (param, value) in enumerate(ranking.items(), start=1):
        text = "nan" if np.isnan(value) else f"{value:.4f}"
        lines.append(f"  {rank}. {param}: {text}")
    lines.append("")
    most = ranking.index[0] if not np.isnan(ranking.iloc[0]) else "n/a"
    lines.append(f"Most influential parameter on final size: {most}")
    return lines


def latent_period_comparison(base_config: dict,
                             factors=(0.0, 0.5, 1.0)) -> dict:
    """Compare SEIR epidemics with different infectiousness in latency.

    Args:
        base_config: SEIR configuration.
        factors: Relative infectiousness of exposed individuals (0 = none).

    Returns:
        dict mapping a label to its summary metrics.
    """
    results = {}
    for factor in factors:
        cfg = dict(base_config)
        cfg["latent_infectiousness"] = float(factor)
        model = SEIRModel(cfg)
        summary = summarize_epidemic(model.run_simulation(), model.N)
        results[f"latent_infectiousness={factor:g}"] = summary
    return results
