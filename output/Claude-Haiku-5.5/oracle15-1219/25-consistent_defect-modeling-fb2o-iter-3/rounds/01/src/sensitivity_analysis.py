"""One-at-a-time parameter sensitivity analysis for the SIR and SEIR models."""

from __future__ import annotations

import os
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

from config import SEIR_DEFAULTS, SIR_DEFAULTS
from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from utils import ensure_dir, get_logger

logger = get_logger()

PERTURBATIONS = (-0.2, -0.1, 0.1, 0.2)

MODEL_SPECS = {
    "SIR": (SIRModel, SIR_DEFAULTS, ("beta", "gamma")),
    "SEIR": (SEIRModel, SEIR_DEFAULTS, ("beta", "sigma", "gamma", "r")),
}


def _pct_change(new: float, base: float) -> float:
    if base == 0.0:
        return 0.0
    return (new - base) / base * 100.0


def summarize_run(result: Dict) -> Dict[str, float]:
    """Peak infectious count, peak day and final recovered count of a run."""
    infectious = np.asarray(result["I"], dtype=float)
    times = np.asarray(result["time"], dtype=float)
    idx = int(np.argmax(infectious))
    return {
        "peak_infectious": float(infectious[idx]),
        "peak_time_days": float(times[idx]),
        "final_recovered": float(np.asarray(result["R"])[-1]),
    }


def run_sensitivity_analysis(perturbations=PERTURBATIONS) -> Tuple[pd.DataFrame, Dict[str, Dict]]:
    """Perturb each parameter by the given relative amounts and record output changes.

    Returns:
        (DataFrame with one row per model/parameter/perturbation, baseline metrics per model).
    """
    rows: List[Dict] = []
    baselines: Dict[str, Dict] = {}
    for model_name, (model_cls, defaults, params) in MODEL_SPECS.items():
        base = summarize_run(model_cls(dict(defaults)).run_simulation())
        baselines[model_name] = base
        for param in params:
            base_value = float(defaults[param])
            for ratio in perturbations:
                cfg = dict(defaults)
                cfg[param] = base_value * (1.0 + ratio)
                metrics = summarize_run(model_cls(cfg).run_simulation())
                rows.append(
                    {
                        "model": model_name,
                        "parameter": param,
                        "base_value": base_value,
                        "perturbation_ratio": ratio,
                        "perturbed_value": cfg[param],
                        "peak_infectious": metrics["peak_infectious"],
                        "peak_time_days": metrics["peak_time_days"],
                        "final_recovered": metrics["final_recovered"],
                        "peak_change_pct": _pct_change(
                            metrics["peak_infectious"], base["peak_infectious"]
                        ),
                        "peak_time_change_pct": _pct_change(
                            metrics["peak_time_days"], base["peak_time_days"]
                        ),
                        "final_recovered_change_pct": _pct_change(
                            metrics["final_recovered"], base["final_recovered"]
                        ),
                    }
                )
    logger.info("sensitivity analysis completed with %d runs", len(rows))
    return pd.DataFrame(rows), baselines


def write_sensitivity_csv(df: pd.DataFrame, path: str) -> str:
    """Write the sensitivity table as CSV."""
    parent = os.path.dirname(path)
    if parent:
        ensure_dir(parent)
    df.to_csv(path, index=False, float_format="%.6g")
    return path


def compute_elasticities(df: pd.DataFrame) -> Dict[str, List[Tuple[str, float]]]:
    """Elasticity of the final recovered count per model, ranked by absolute value.

    Elasticity = mean(output % change / input % change) over the perturbations.
    """
    ranking: Dict[str, List[Tuple[str, float]]] = {}
    for model_name, sub in df.groupby("model", sort=False):
        values = []
        for param, grp in sub.groupby("parameter", sort=False):
            elasticity = (grp["final_recovered_change_pct"] / (grp["perturbation_ratio"] * 100.0)).mean()
            values.append((str(param), float(elasticity)))
        ranking[str(model_name)] = sorted(values, key=lambda item: -abs(item[1]))
    return ranking


def write_sensitivity_summary(df: pd.DataFrame, baselines: Dict[str, Dict], path: str) -> Dict[str, List[Tuple[str, float]]]:
    """Write a text summary of the sensitivity analysis and return the elasticity ranking."""
    parent = os.path.dirname(path)
    if parent:
        ensure_dir(parent)
    ranking = compute_elasticities(df)
    lines = [
        "Parameter sensitivity analysis summary",
        "=" * 64,
        f"Perturbations (relative): {', '.join(f'{p:+.0%}' for p in PERTURBATIONS)}",
        "Outputs: peak infectious count, peak day, final recovered count",
        "",
    ]
    for model_name, base in baselines.items():
        lines.append(
            f"Baseline {model_name}: peak I = {base['peak_infectious']:.2f} at day "
            f"{base['peak_time_days']:.0f}, final R = {base['final_recovered']:.2f}"
        )
    lines.append("")
    for model_name, entries in ranking.items():
        lines.append(f"{model_name} elasticity of final recovered count (ranked by |value|):")
        for param, value in entries:
            lines.append(f"  {param:<8s} {value:+.4f}")
        if entries:
            lines.append(f"  most sensitive parameter: {entries[0][0]}")
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("sensitivity summary written to %s", path)
    return ranking
