"""Prediction error metrics, sensitivity analysis and latent-period comparison."""

from __future__ import annotations

import logging
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel

logger = logging.getLogger(__name__)


def prediction_errors(observed: Sequence[float], predicted: Sequence[float]) -> dict[str, float]:
    """Return MSE, MAE and RMSE between observed and predicted series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted series must have the same length")
    if obs.size == 0:
        raise ValueError("cannot compute errors on empty series")
    if not (np.all(np.isfinite(obs)) and np.all(np.isfinite(pred))):
        raise ValueError("series contain non-finite values")
    diff = pred - obs
    mse = float(np.mean(diff ** 2))
    return {"MSE": mse, "MAE": float(np.mean(np.abs(diff))), "RMSE": math.sqrt(mse)}


def compare_models(
    observed: Sequence[float],
    predictions: Mapping[str, Sequence[float]],
    path: Path | str,
) -> dict[str, dict[str, float]]:
    """Compare model predictions (plus a persistence baseline) and write a report."""
    obs = np.asarray(observed, dtype=float)
    candidates: dict[str, np.ndarray] = {name: np.asarray(p, dtype=float) for name, p in predictions.items()}
    candidates["Persistence baseline"] = np.concatenate(([obs[0]], obs[:-1]))
    table = {name: prediction_errors(obs, pred) for name, pred in candidates.items()}
    best = min(table, key=lambda name: table[name]["MSE"])
    lines = [
        "Model comparison (observed active infections I)",
        "=" * 50,
        f"{'Model':<22}{'MSE':>16}{'MAE':>16}{'RMSE':>16}",
    ]
    for name, errors in table.items():
        lines.append(
            f"{name:<22}{errors['MSE']:>16.6g}{errors['MAE']:>16.6g}{errors['RMSE']:>16.6g}"
        )
    lines.append("")
    lines.append(f"Lowest MSE: {best}")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return table


def _seir_metrics(config: Mapping[str, Any]) -> dict[str, float]:
    model = SEIRModel(dict(config))
    result = model.run_simulation()
    infected = result["I"]
    peak_index = int(np.argmax(infected))
    population = model.N
    return {
        "peak_infected": float(infected[peak_index]),
        "peak_day": float(peak_index),
        "final_recovered": float(result["R"][-1]),
        "attack_rate": float(1.0 - result["S"][-1] / population),
    }


def _relative_index(new: float, base: float, rel: float) -> float:
    if base == 0 or rel == 0:
        return float("nan")
    return ((new - base) / base) / rel


def sensitivity_analysis(
    base_config: Mapping[str, Any],
    parameters: Sequence[str] = ("beta", "sigma", "gamma"),
    rel_changes: Sequence[float] = (-0.2, -0.1, 0.1, 0.2),
) -> pd.DataFrame:
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter is perturbed by the relative changes in ``rel_changes``.
    The normalised sensitivity index is (relative change in output) / (relative change in input).
    """
    base = dict(base_config)
    base.pop("S0", None)
    base_metrics = _seir_metrics(base)
    rows: list[dict[str, Any]] = [
        {
            "parameter": "baseline",
            "relative_change": 0.0,
            "value": float("nan"),
            **base_metrics,
            "sensitivity_peak": float("nan"),
            "sensitivity_final": float("nan"),
        }
    ]
    for name in parameters:
        if name not in base:
            raise ValueError(f"parameter {name!r} is missing from the base configuration")
        for rel in rel_changes:
            cfg = dict(base)
            cfg[name] = float(base[name]) * (1.0 + rel)
            metrics = _seir_metrics(cfg)
            rows.append(
                {
                    "parameter": name,
                    "relative_change": rel,
                    "value": cfg[name],
                    **metrics,
                    "sensitivity_peak": _relative_index(
                        metrics["peak_infected"], base_metrics["peak_infected"], rel
                    ),
                    "sensitivity_final": _relative_index(
                        metrics["final_recovered"], base_metrics["final_recovered"], rel
                    ),
                }
            )
    return pd.DataFrame(rows)


def write_sensitivity_summary(path: Path | str, df: pd.DataFrame) -> Path:
    """Summarise mean absolute sensitivity indices per parameter."""
    lines = ["Sensitivity analysis summary (SEIR model)", "=" * 45]
    perturbed = df[df["parameter"] != "baseline"]
    ranking: list[tuple[str, float, float]] = []
    for name, group in perturbed.groupby("parameter"):
        peak = float(np.nanmean(np.abs(group["sensitivity_peak"].to_numpy(dtype=float))))
        final = float(np.nanmean(np.abs(group["sensitivity_final"].to_numpy(dtype=float))))
        ranking.append((str(name), peak, final))
    ranking.sort(key=lambda item: (-item[1] if not math.isnan(item[1]) else 0.0))
    lines.append(f"{'Parameter':<12}{'mean |S| peak':>18}{'mean |S| final':>18}")
    for name, peak, final in ranking:
        lines.append(f"{name:<12}{peak:>18.6g}{final:>18.6g}")
    if ranking:
        most = ranking[0][0]
        lines.append("")
        lines.append(f"Most influential parameter on peak infections: {most}")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def latent_period_comparison(
    base_config: Mapping[str, Any],
    infectivity_levels: Sequence[float],
    path: Path | str,
) -> list[dict[str, float]]:
    """Compare SEIR outcomes with different infectiousness during the incubation period.

    Level 0.0 means exposed individuals are not infectious (standard model).
    """
    base = dict(base_config)
    base.pop("S0", None)
    results: list[dict[str, float]] = []
    for level in infectivity_levels:
        cfg = dict(base)
        cfg["latent_infectivity"] = float(level)
        model = SEIRModel(cfg)
        sim = model.run_simulation()
        infected = sim["I"]
        peak_index = int(np.argmax(infected))
        results.append(
            {
                "latent_infectivity": float(level),
                "peak_infected": float(infected[peak_index]),
                "peak_day": float(peak_index),
                "total_infections": float(model.N - sim["S"][-1]),
                "final_recovered": float(sim["R"][-1]),
            }
        )
    baseline = results[0]
    lines = [
        "Latent (incubation) period infectiousness comparison",
        "=" * 55,
        f"{'latent_infectivity':>18}{'peak_I':>14}{'peak_day':>10}{'total_inf':>14}{'final_R':>14}{'dPeak%':>10}",
    ]
    for row in results:
        delta = (
            100.0 * (row["peak_infected"] - baseline["peak_infected"]) / baseline["peak_infected"]
            if baseline["peak_infected"] != 0
            else float("nan")
        )
        lines.append(
            f"{row['latent_infectivity']:>18.3f}{row['peak_infected']:>14.4f}"
            f"{row['peak_day']:>10.0f}{row['total_infections']:>14.4f}"
            f"{row['final_recovered']:>14.4f}{delta:>10.2f}"
        )
    lines.append("")
    lines.append("Level 0.0 = incubation period not infectious (standard SEIR).")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return results
