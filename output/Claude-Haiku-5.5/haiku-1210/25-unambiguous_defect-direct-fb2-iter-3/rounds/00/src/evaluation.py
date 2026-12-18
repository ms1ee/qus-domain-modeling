"""Model evaluation: error metrics, sensitivity analysis, model comparison,
latent-period infectiousness comparison and text report writing."""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)


def write_lines(path, lines):
    """Write a list of text lines to a file, creating parent folders."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(target)


def compute_error_metrics(observed, predicted):
    """Mean squared error and mean absolute error over finite paired values.

    Returns:
        dict with keys MSE, MAE and n (number of points used).
    """
    obs = np.asarray(observed, dtype=float).ravel()
    pred = np.asarray(predicted, dtype=float).ravel()
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: observed {obs.shape} vs predicted {pred.shape}")
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not np.any(mask):
        raise ValueError("no finite pairs available for error computation")
    err = pred[mask] - obs[mask]
    return {
        "MSE": float(np.mean(err ** 2)),
        "MAE": float(np.mean(np.abs(err))),
        "n": int(mask.sum()),
    }


def summarize_seir(result):
    """Peak infection, peak day and final size of an SEIR-type result."""
    infected = np.asarray(result["I"], dtype=float)
    peak_idx = int(np.argmax(infected))
    return {
        "R0_basic": float(result.get("R0_basic", np.nan)),
        "peak_I": float(infected[peak_idx]),
        "peak_day": int(np.asarray(result["time"])[peak_idx]),
        "final_R": float(np.asarray(result["R"])[-1]),
        "total_infected": float(np.asarray(result["R"])[-1] + np.asarray(result["I"])[-1]
                                + np.asarray(result["E"])[-1]),
    }


def summarize_spatial(result):
    """Summary statistics of a spatial Brownian simulation."""
    total = float(result["S"][0] + result["E"][0] + result["I"][0] + result["R"][0])
    infected = np.asarray(result["I"], dtype=float)
    return {
        "population": total,
        "peak_I": float(infected.max()),
        "peak_day": int(np.argmax(infected)),
        "total_infected": float(total - result["S"][-1]),
        "final_R": float(result["R"][-1]),
        "peak_isolated": float(np.max(result["isolated"])),
    }


def run_sensitivity_analysis(base_config, parameters, factors):
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter is multiplied by each factor (others held at base values).

    Returns:
        (dataframe, elasticities): the table of runs and, per parameter, the
        elasticity of the peak infection with respect to the parameter
        (relative change in peak per relative change in parameter).
    """
    base_result = SEIRModel(base_config).run_simulation()
    base_peak = summarize_seir(base_result)["peak_I"]
    rows = []
    elasticities = {}
    f_lo, f_hi = float(min(factors)), float(max(factors))

    for name in parameters:
        if name not in base_config:
            raise KeyError(f"sensitivity parameter '{name}' missing from SEIR config")
        base_value = float(base_config[name])
        peaks = {}
        for factor in factors:
            cfg = dict(base_config)
            cfg[name] = base_value * float(factor)
            metrics = summarize_seir(SEIRModel(cfg).run_simulation())
            peaks[float(factor)] = metrics["peak_I"]
            rows.append({
                "parameter": name,
                "factor": float(factor),
                "value": cfg[name],
                "R0_basic": metrics["R0_basic"],
                "peak_I": metrics["peak_I"],
                "peak_day": metrics["peak_day"],
                "total_infected": metrics["total_infected"],
            })
        if base_peak > 0 and f_hi > f_lo:
            elasticities[name] = ((peaks[f_hi] - peaks[f_lo]) / base_peak) / (f_hi - f_lo)
        else:
            elasticities[name] = float("nan")
    return pd.DataFrame(rows), elasticities


def write_sensitivity_outputs(df, elasticities, csv_path, summary_path):
    """Write the sensitivity CSV and a short summary text file."""
    target = Path(csv_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(target, index=False)

    ranked = sorted(
        ((name, value) for name, value in elasticities.items() if np.isfinite(value)),
        key=lambda item: abs(item[1]),
        reverse=True,
    )
    lines = ["Sensitivity analysis summary (SEIR, peak infection)", "=" * 52]
    lines.append("Elasticity = (relative change in peak I) / (relative change in parameter)")
    for name, value in elasticities.items():
        lines.append(f"  {name:<8s}: {value:+.4f}")
    if ranked:
        lines.append("")
        lines.append(f"Most influential parameter: {ranked[0][0]} "
                     f"(|elasticity| = {abs(ranked[0][1]):.4f})")
    write_lines(summary_path, lines)
    return str(target)


def compare_models(observed, predictions):
    """Compare predictions of several models against observations.

    Args:
        observed: observed series.
        predictions: dict mapping model name to predicted series.

    Returns:
        DataFrame with columns model, MSE, MAE, n sorted by MSE (best first).
    """
    rows = []
    for name, predicted in predictions.items():
        if predicted is None:
            rows.append({"model": name, "MSE": np.nan, "MAE": np.nan, "n": 0})
            continue
        metrics = compute_error_metrics(observed, predicted)
        rows.append({"model": name, **metrics})
    df = pd.DataFrame(rows, columns=["model", "MSE", "MAE", "n"])
    return df.sort_values("MSE", na_position="last").reset_index(drop=True)


def write_model_comparison(df, path, observed_label="active infected (I)"):
    """Write the model prediction-accuracy table to a text file."""
    lines = [
        "Model prediction accuracy comparison",
        "=" * 40,
        f"Observed quantity: {observed_label}",
        "Metrics: MSE (mean squared error), MAE (mean absolute error)",
        "",
        df.to_string(index=False),
        "",
    ]
    valid = df.dropna(subset=["MSE"])
    if not valid.empty:
        best = valid.iloc[0]
        lines.append(f"Best model by MSE: {best['model']} (MSE={best['MSE']:.4f}, "
                     f"MAE={best['MAE']:.4f})")
    return write_lines(path, lines)


def latent_period_comparison(base_config, levels):
    """Compare SEIR outcomes for different infectiousness during the latent period.

    Each level is the relative infectiousness of exposed individuals
    (0 = not infectious, 1 = as infectious as infected individuals).

    Returns:
        DataFrame with one row per level, including percentage changes of the
        peak and total infections relative to the first level.
    """
    rows = []
    for level in levels:
        cfg = dict(base_config)
        cfg["latent_infectiousness"] = float(level)
        metrics = summarize_seir(SEIRModel(cfg).run_simulation())
        rows.append({"latent_infectiousness": float(level), **metrics})
    df = pd.DataFrame(rows)
    if not df.empty:
        ref = df.iloc[0]
        df["peak_change_pct"] = 100.0 * (df["peak_I"] - ref["peak_I"]) / max(ref["peak_I"], 1e-12)
        df["total_change_pct"] = 100.0 * (df["total_infected"] - ref["total_infected"]) / max(
            ref["total_infected"], 1e-12)
    return df


def write_latent_period_comparison(df, path):
    """Write the latent-period infectiousness comparison to a text file."""
    lines = [
        "Comparison of infectiousness during the incubation (latent) period",
        "=" * 66,
        "latent_infectiousness = relative infectiousness of exposed individuals",
        "The first row is the reference model (no latent infectiousness).",
        "",
        df.to_string(index=False),
    ]
    return write_lines(path, lines)


def write_text_report(path, title, sections):
    """Write a report made of titled sections.

    Args:
        path: output file.
        title: report title.
        sections: list of (heading, lines) pairs.
    """
    lines = [title, "=" * len(title), ""]
    for heading, body in sections:
        lines.append(heading)
        lines.append("-" * len(heading))
        lines.extend(body if body else ["(no data)"])
        lines.append("")
    return write_lines(path, lines)


__all__ = [
    "compute_error_metrics",
    "summarize_seir",
    "summarize_spatial",
    "run_sensitivity_analysis",
    "write_sensitivity_outputs",
    "compare_models",
    "write_model_comparison",
    "latent_period_comparison",
    "write_latent_period_comparison",
    "write_text_report",
    "write_lines",
]

# SIRModel is imported so that evaluation utilities can be used with SIR
# configurations as well; it is intentionally referenced here.
_SIR_CLASS = SIRModel
