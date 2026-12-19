"""Model evaluation: error metrics, sensitivity, latent-period and isolation
comparisons, and model comparison files."""

from __future__ import annotations

import csv
import logging
import os
from typing import Dict, List, Sequence, Tuple

import numpy as np

from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")


def _pair(observed, predicted) -> Tuple[np.ndarray, np.ndarray]:
    """Convert to float arrays, check lengths and drop non-finite pairs."""
    obs = np.asarray(observed, dtype=float).ravel()
    pred = np.asarray(predicted, dtype=float).ravel()
    if obs.size != pred.size:
        raise ValueError(f"length mismatch: {obs.size} observed vs "
                         f"{pred.size} predicted")
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not np.any(mask):
        raise ValueError("no finite observed/predicted pairs")
    return obs[mask], pred[mask]


def mean_squared_error(observed, predicted) -> float:
    """Mean squared error."""
    obs, pred = _pair(observed, predicted)
    return float(np.mean((obs - pred) ** 2))


def mean_absolute_error(observed, predicted) -> float:
    """Mean absolute error."""
    obs, pred = _pair(observed, predicted)
    return float(np.mean(np.abs(obs - pred)))


def summarise_epidemic(infected, removed) -> dict:
    """Peak infected, peak day and final removed count of a trajectory."""
    infected = np.asarray(infected, dtype=float)
    removed = np.asarray(removed, dtype=float)
    peak_index = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[peak_index]),
        "peak_day": peak_index,
        "final_removed": float(removed[-1]),
    }


def _pct_change(value: float, base: float) -> float:
    """Percentage change relative to a base value (0 if base is 0)."""
    if base == 0:
        return 0.0
    return (value - base) / abs(base) * 100.0


def run_sensitivity_analysis(
        base_config: dict, csv_path: str, summary_path: str,
        variations: Sequence[float] = (-0.2, -0.1, 0.1, 0.2),
        parameters: Sequence[str] = SENSITIVITY_PARAMETERS
) -> Tuple[List[dict], List[Tuple[str, float]]]:
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter is varied by the given relative amounts; the response is
    the peak infected count and final epidemic size.

    Returns:
        (rows written to the CSV, ranking of (parameter, max |peak change %|)
        sorted from most to least sensitive)
    """
    base = SEIRModel(base_config).run_simulation()
    base_summary = summarise_epidemic(base["I"], base["R"])

    rows: List[dict] = []
    for name in parameters:
        if name not in base_config or base_config[name] is None:
            logger.warning("sensitivity: parameter %s missing from config",
                           name)
            continue
        nominal = float(base_config[name])
        for variation in variations:
            cfg = dict(base_config)
            value = nominal * (1.0 + variation)
            cfg[name] = value
            model = SEIRModel(cfg)
            result = model.run_simulation()
            summary = summarise_epidemic(result["I"], result["R"])
            rows.append({
                "parameter": name,
                "variation_percent": round(variation * 100.0, 3),
                "parameter_value": value,
                "R0_basic": result["R0_basic"],
                "peak_infected": summary["peak_infected"],
                "peak_day": summary["peak_day"],
                "final_size": summary["final_removed"],
                "peak_change_percent": _pct_change(
                    summary["peak_infected"], base_summary["peak_infected"]),
                "final_size_change_percent": _pct_change(
                    summary["final_removed"], base_summary["final_removed"]),
            })

    os.makedirs(os.path.dirname(csv_path) or ".", exist_ok=True)
    fieldnames = list(rows[0].keys()) if rows else ["parameter"]
    with open(csv_path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    ranking: Dict[str, float] = {}
    for row in rows:
        ranking[row["parameter"]] = max(ranking.get(row["parameter"], 0.0),
                                        abs(row["peak_change_percent"]))
    ordered = sorted(ranking.items(), key=lambda item: item[1], reverse=True)

    lines = ["Sensitivity analysis summary (SEIR, one-at-a-time)", "=" * 50,
             f"Baseline: peak infected = {base_summary['peak_infected']:.2f} "
             f"on day {base_summary['peak_day']}, final removed = "
             f"{base_summary['final_removed']:.2f}",
             f"Variations (%): {[round(v * 100, 1) for v in variations]}",
             "Parameters ranked by max |change in peak infected| (%):"]
    for rank, (name, value) in enumerate(ordered, start=1):
        lines.append(f"  {rank}. {name}: {value:.2f}%")
    os.makedirs(os.path.dirname(summary_path) or ".", exist_ok=True)
    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("wrote %s and %s", csv_path, summary_path)
    return rows, ordered


def compare_models(observed: Dict[str, np.ndarray],
                   predictions: Dict[str, Dict[str, np.ndarray]],
                   output_path: str) -> List[dict]:
    """Compare model predictions of I and R with observations.

    Args:
        observed: dict with "I" and "R" observed arrays.
        predictions: model name -> dict with "I" and "R" predicted arrays.
        output_path: destination text file.

    Returns:
        rows sorted by total MSE (best model first).
    """
    rows = []
    for name, pred in predictions.items():
        obs_all = np.concatenate([observed["I"], observed["R"]])
        pred_all = np.concatenate([pred["I"], pred["R"]])
        rows.append({
            "model": name,
            "MSE_I": mean_squared_error(observed["I"], pred["I"]),
            "MAE_I": mean_absolute_error(observed["I"], pred["I"]),
            "MSE_R": mean_squared_error(observed["R"], pred["R"]),
            "MAE_R": mean_absolute_error(observed["R"], pred["R"]),
            "MSE": mean_squared_error(obs_all, pred_all),
            "MAE": mean_absolute_error(obs_all, pred_all),
        })
    rows.sort(key=lambda row: row["MSE"])

    lines = ["Model comparison: prediction accuracy against observed data",
             "=" * 60]
    for row in rows:
        lines.append(
            f"{row['model']}: MSE = {row['MSE']:.6g}, MAE = {row['MAE']:.6g}"
            f" | I: MSE = {row['MSE_I']:.6g}, MAE = {row['MAE_I']:.6g}"
            f" | R: MSE = {row['MSE_R']:.6g}, MAE = {row['MAE_R']:.6g}")
    if rows:
        lines.append("")
        lines.append(f"Conclusion: {rows[0]['model']} gives the lowest "
                     "overall prediction error.")
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("wrote %s", output_path)
    return rows


def latent_period_comparison(base_config: dict, output_path: str,
                             factors: Sequence[float] = (0.0, 0.5, 1.0)
                             ) -> List[dict]:
    """Compare SEIR outcomes with different latent-period infectiousness.

    Args:
        base_config: SEIR configuration.
        output_path: destination text file.
        factors: values of the relative infectiousness of exposed individuals
            (0 means no transmission during the incubation period).

    Returns:
        list of result rows.
    """
    rows = []
    baseline = None
    for factor in factors:
        cfg = dict(base_config)
        cfg["latent_infectiousness"] = float(factor)
        model = SEIRModel(cfg)
        result = model.run_simulation()
        summary = summarise_epidemic(result["I"], result["R"])
        total_infected = float(result["S"][0] - result["S"][-1])
        row = {
            "latent_infectiousness": float(factor),
            "R0_basic": result["R0_basic"],
            "peak_infected": summary["peak_infected"],
            "peak_day": summary["peak_day"],
            "final_removed": summary["final_removed"],
            "total_infected": total_infected,
        }
        if factor == 0.0:
            baseline = row
        rows.append(row)

    if baseline is None and rows:
        baseline = rows[0]
    lines = ["Latent-period infectiousness comparison (SEIR)", "=" * 50]
    for row in rows:
        change = _pct_change(row["total_infected"],
                             baseline["total_infected"])
        lines.append(
            f"latent infectiousness c = {row['latent_infectiousness']:.2f}: "
            f"R0 = {row['R0_basic']:.4f}, peak infected = "
            f"{row['peak_infected']:.2f} (day {row['peak_day']}), "
            f"total infected = {row['total_infected']:.2f} "
            f"({change:+.2f}% vs. baseline)")
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("wrote %s", output_path)
    return rows


def compare_spatial_isolation(spatial_config: dict,
                              seeds: Sequence[int] = (1, 2, 3)) -> dict:
    """Average spatial outcomes with and without isolation over several seeds.

    Returns:
        dict scenario name -> summary statistics.
    """
    scenarios = {
        "no_isolation": {"v1": 0.0, "v2": 0.0},
        "with_isolation": {},
    }
    summary = {}
    for name, override in scenarios.items():
        peaks, totals = [], []
        for seed in seeds:
            cfg = dict(spatial_config)
            cfg.update(override)
            cfg["seed"] = int(seed)
            model = SpatialBrownianModel(cfg)
            history = model.run_simulation()
            peaks.append(float(history["I"].max()))
            totals.append(float(model.num_individuals - history["S"][-1]))
        summary[name] = {
            "mean_peak_infected": float(np.mean(peaks)),
            "mean_total_infected": float(np.mean(totals)),
            "seeds": [int(s) for s in seeds],
        }
    base = summary["no_isolation"]["mean_total_infected"]
    if base > 0:
        reduction = (base - summary["with_isolation"]["mean_total_infected"]) \
            / base * 100.0
    else:
        reduction = 0.0
    summary["total_infection_reduction_percent"] = reduction
    return summary
