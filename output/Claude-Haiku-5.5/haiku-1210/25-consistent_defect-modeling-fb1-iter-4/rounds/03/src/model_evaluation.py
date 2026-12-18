"""Model evaluation: prediction metrics, sensitivity analysis, latent-period and
isolation-strategy comparisons."""

import logging
import os
from dataclasses import dataclass

import numpy as np
import pandas as pd

from config import ISOLATION_STRATEGIES, SEIR_PARAMS, SPATIAL_PARAMS
from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel

logger = logging.getLogger(__name__)


@dataclass
class PredictionMetric:
    """MSE and MAE of one model's predictions."""

    modelName: str
    mse: float
    mae: float


@dataclass
class LatentPeriodComparison:
    """Outcome of an SEIR run with or without latent-period infectiousness."""

    withInfectiousness: bool
    peakInfected: float
    peakDay: int
    totalInfected: float


# ------------------------------------------------------------------ metrics
def calculate_mse(observed, predicted):
    """Mean squared error between two equally long sequences."""
    observed = np.asarray(observed, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    if observed.shape != predicted.shape:
        raise ValueError("observed and predicted must have the same shape")
    return float(np.mean((observed - predicted) ** 2))


def calculate_mae(observed, predicted):
    """Mean absolute error between two equally long sequences."""
    observed = np.asarray(observed, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    if observed.shape != predicted.shape:
        raise ValueError("observed and predicted must have the same shape")
    return float(np.mean(np.abs(observed - predicted)))


def compare_predictions(observed, predictions):
    """Compute MSE and MAE for each model.

    Parameters
    ----------
    observed : array-like
        Observed infected counts.
    predictions : dict
        Mapping model name -> predicted infected array.

    Returns
    -------
    list[PredictionMetric]
        Metrics sorted by MSE (best first).
    """
    metrics = []
    for name, predicted in predictions.items():
        n = min(len(observed), len(predicted))
        metrics.append(
            PredictionMetric(
                modelName=name,
                mse=calculate_mse(observed[:n], predicted[:n]),
                mae=calculate_mae(observed[:n], predicted[:n]),
            )
        )
    return sorted(metrics, key=lambda m: m.mse)


def write_model_comparison(path, metrics, note=""):
    """Write the model comparison table to a text file."""
    lines = ["Model prediction accuracy comparison (infected counts)", "=" * 56]
    if note:
        lines.append(note)
    lines.append(f"{'Model':<12}{'MSE':>18}{'MAE':>18}")
    for metric in metrics:
        lines.append(f"{metric.modelName:<12}{metric.mse:>18.4f}{metric.mae:>18.4f}")
    if metrics:
        lines.append("")
        lines.append(f"Best model by MSE: {metrics[0].modelName}")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


# ------------------------------------------------------------- sensitivity
def _seir_metrics(config):
    """Peak infected, peak day and final epidemic size for an SEIR configuration."""
    result = SEIRModel(config).run_simulation()
    infected = result["I"]
    peak = float(infected.max())
    peak_day = int(np.argmax(infected))
    final_size = float(config["N"] - result["S"][-1])
    return peak, peak_day, final_size


def sensitivity_analysis(base_config=None, parameters=("beta", "sigma", "gamma", "r"),
                         relative_changes=(-0.1, 0.1)):
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter is perturbed by the given relative changes; the relative change in
    peak infected and final epidemic size is compared to the perturbation to give an
    elasticity (relative output change / relative input change).

    Returns
    -------
    list[dict]
        One row per (parameter, perturbation).
    """
    base = dict(SEIR_PARAMS)
    if base_config:
        base.update(base_config)
    base_peak, base_peak_day, base_final = _seir_metrics(base)

    rows = []
    for parameter in parameters:
        for ratio in relative_changes:
            cfg = dict(base)
            cfg[parameter] = base[parameter] * (1.0 + ratio)
            peak, peak_day, final_size = _seir_metrics(cfg)
            rel_peak = (peak - base_peak) / base_peak if base_peak else 0.0
            rel_final = (final_size - base_final) / base_final if base_final else 0.0
            elasticity_final = rel_final / ratio if ratio else 0.0
            rows.append(
                {
                    "parameter": parameter,
                    "perturbation_ratio": ratio,
                    "perturbed_value": cfg[parameter],
                    "base_value": base[parameter],
                    "peak_infected": peak,
                    "peak_day": peak_day,
                    "final_size": final_size,
                    "relative_change_peak": rel_peak,
                    "relative_change_final_size": rel_final,
                    "elasticity_final_size": elasticity_final,
                }
            )
    return rows


def write_sensitivity_outputs(rows, csv_path, summary_path):
    """Write sensitivity rows to CSV and a readable summary text file."""
    frame = pd.DataFrame(rows)
    frame.to_csv(csv_path, index=False)

    lines = ["Sensitivity analysis summary (SEIR model)", "=" * 44]
    ranking = (
        frame.assign(abs_elasticity=frame["elasticity_final_size"].abs())
        .groupby("parameter")["abs_elasticity"]
        .mean()
        .sort_values(ascending=False)
    )
    lines.append("Parameters ranked by mean |elasticity| of final epidemic size:")
    for parameter, value in ranking.items():
        lines.append(f"  {parameter}: {value:.4f}")
    lines.append("")
    lines.append("Details:")
    for row in rows:
        lines.append(
            f"  {row['parameter']} x{1 + row['perturbation_ratio']:.2f}: "
            f"peak={row['peak_infected']:.1f} (day {row['peak_day']}), "
            f"final size={row['final_size']:.1f}, "
            f"elasticity={row['elasticity_final_size']:.4f}"
        )
    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return csv_path, summary_path


# ------------------------------------------------------------ latent period
def compare_latent_infectiousness(base_config=None):
    """Run SEIR with and without infectiousness during the incubation period."""
    base = dict(SEIR_PARAMS)
    if base_config:
        base.update(base_config)
    rows = []
    for flag in (False, True):
        cfg = dict(base)
        cfg["latent_infectiousness"] = flag
        result = SEIRModel(cfg).run_simulation()
        infected = result["I"]
        rows.append(
            LatentPeriodComparison(
                withInfectiousness=flag,
                peakInfected=float(infected.max()),
                peakDay=int(np.argmax(infected)),
                totalInfected=float(cfg["N"] - result["S"][-1]),
            )
        )
    return rows


def write_latent_comparison(path, rows):
    """Write the latent-period comparison to a text file."""
    lines = ["Latent-period infectiousness comparison (SEIR model)", "=" * 52]
    lines.append(
        f"{'Infectious while exposed':<26}{'Peak infected':>16}{'Peak day':>10}{'Total infected':>18}"
    )
    for row in rows:
        label = "yes" if row.withInfectiousness else "no"
        lines.append(
            f"{label:<26}{row.peakInfected:>16.2f}{row.peakDay:>10d}{row.totalInfected:>18.2f}"
        )
    if len(rows) == 2:
        delta = rows[1].totalInfected - rows[0].totalInfected
        lines.append("")
        lines.append(f"Extra total infections when exposed individuals are infectious: {delta:.2f}")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


# ------------------------------------------------------- spatial isolation
def compare_isolation_strategies(base_config=None, strategies=None):
    """Run the spatial model under several isolation strategies with the same seed.

    Returns
    -------
    list[dict]
        One row per strategy with peak infected, total infected and peak isolated.
    """
    strategies = strategies or ISOLATION_STRATEGIES
    rows = []
    for name, (v1, v2, duration) in strategies.items():
        cfg = dict(SPATIAL_PARAMS)
        if base_config:
            cfg.update(base_config)
        cfg.update({"v1": v1, "v2": v2, "isolation_duration": duration})
        model = SpatialBrownianModel(cfg)
        history = model.run_simulation()
        rows.append(
            {
                "strategy": name,
                "v1": v1,
                "v2": v2,
                "isolation_duration": duration,
                "peak_infected": float(history["I"].max()),
                "peak_day": int(np.argmax(history["I"])),
                "total_infected": float(cfg["num_individuals"] - history["S"][-1]),
                "peak_isolated": float(history["isolated"].max()),
            }
        )
        logger.info("Isolation strategy %s: peak infected %.0f", name, rows[-1]["peak_infected"])
    return rows


def write_isolation_strategy_comparison(path, rows):
    """Write the spatial isolation strategy comparison to a text file."""
    lines = ["Spatial isolation strategy comparison", "=" * 38]
    lines.append(
        f"{'Strategy':<26}{'v1':>8}{'v2':>8}{'Peak I':>10}{'Peak day':>10}"
        f"{'Total inf.':>12}{'Peak iso.':>11}"
    )
    for row in rows:
        lines.append(
            f"{row['strategy']:<26}{row['v1']:>8.3f}{row['v2']:>8.3f}"
            f"{row['peak_infected']:>10.0f}{row['peak_day']:>10d}"
            f"{row['total_infected']:>12.0f}{row['peak_isolated']:>11.0f}"
        )
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path
