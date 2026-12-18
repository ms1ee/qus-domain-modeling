"""Model evaluation: prediction accuracy, sensitivity analysis, latent-period and spatial studies."""

from __future__ import annotations

import logging
import math

import numpy as np
import pandas as pd

from config import SEIR_DEFAULTS, SPATIAL_DEFAULTS
from models.base import merge_config
from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel

logger = logging.getLogger(__name__)


# ----------------------------------------------------------- metrics
def compute_error_metrics(observed, predicted) -> dict:
    """Mean squared error and mean absolute error between two equal-length series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: observed {obs.shape} vs predicted {pred.shape}")
    if obs.size == 0:
        raise ValueError("cannot compute metrics for empty series")
    if not (np.all(np.isfinite(obs)) and np.all(np.isfinite(pred))):
        raise ValueError("series contain non-finite values")
    diff = pred - obs
    return {"mse": float(np.mean(diff ** 2)), "mae": float(np.mean(np.abs(diff)))}


def outcome_metrics(result: dict, population: float) -> dict:
    """Peak infectious count, peak day and final epidemic size of a simulation.

    The final epidemic size is the number of individuals ever infected:
    population minus those still susceptible (and, when present, isolated susceptibles).
    """
    infected = np.asarray(result["I"], dtype=float)
    peak_day = int(np.argmax(infected))
    remaining = float(result["S"][-1])
    if "Sq" in result:
        remaining += float(result["Sq"][-1])
    return {
        "peak_infected": float(infected[peak_day]),
        "peak_day": peak_day,
        "final_size": float(population) - remaining,
    }


def compare_predictions(observed, predictions: dict) -> list[dict]:
    """Compute MSE and MAE for each named prediction series, ranked by MSE."""
    rows = []
    for name, predicted in predictions.items():
        metrics = compute_error_metrics(observed, predicted)
        rows.append({"model_name": name, **metrics})
    return sorted(rows, key=lambda row: row["mse"])


# ------------------------------------------------------- sensitivity
def run_sensitivity_analysis(base_config=None, parameters=None, perturbations=None) -> pd.DataFrame:
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter is multiplied by (1 + p) for every perturbation p.  A
    baseline row (parameter "baseline", perturbation 0) is included first.
    """
    cfg = merge_config(SEIR_DEFAULTS, base_config)
    parameters = list(parameters or ("beta", "r", "sigma", "gamma"))
    perturbations = list(perturbations or (-0.2, -0.1, 0.1, 0.2))

    rows = []

    def add_row(label, value_name, value, perturb, run_cfg):
        model = SEIRModel(run_cfg)
        result = model.run_simulation()
        metrics = outcome_metrics(result, model.N)
        rows.append({
            "parameter": label,
            "perturbation_percent": perturb,
            "parameter_value": value,
            "peak_infected": metrics["peak_infected"],
            "peak_day": metrics["peak_day"],
            "final_epidemic_size": metrics["final_size"],
            "basic_reproduction_number": model.basic_reproduction_number,
        })

    add_row("baseline", "none", float("nan"), 0.0, cfg)
    for name in parameters:
        base_value = float(cfg[name])
        for perturb in perturbations:
            run_cfg = dict(cfg)
            run_cfg[name] = base_value * (1.0 + perturb)
            try:
                add_row(name, name, run_cfg[name], perturb, run_cfg)
            except ValueError as exc:
                logger.warning("Skipping %s %+.0f%%: %s", name, perturb * 100, exc)
    return pd.DataFrame(rows)


def summarise_sensitivity(table: pd.DataFrame) -> list[str]:
    """Text summary: elasticities of final size and peak around +/-10 % perturbations."""
    lines = [
        "Sensitivity analysis summary (SEIR model)",
        "Elasticity = relative change of the outcome per relative change of the parameter,",
        "estimated from the +10% and -10% perturbations: (f(+10%) - f(-10%)) / f(base) / 0.2",
        "",
    ]
    baseline = table[table["parameter"] == "baseline"]
    if baseline.empty:
        return lines + ["No baseline run available."]
    base = baseline.iloc[0]
    for name in [p for p in table["parameter"].unique() if p != "baseline"]:
        sub = table[table["parameter"] == name]
        up = sub[np.isclose(sub["perturbation_percent"], 0.1)]
        down = sub[np.isclose(sub["perturbation_percent"], -0.1)]
        if up.empty or down.empty:
            lines.append(f"{name}: insufficient data for elasticity")
            continue
        e_size = _elasticity(up["final_epidemic_size"].iloc[0], down["final_epidemic_size"].iloc[0],
                             base["final_epidemic_size"])
        e_peak = _elasticity(up["peak_infected"].iloc[0], down["peak_infected"].iloc[0],
                             base["peak_infected"])
        lines.append(f"{name}: final-size elasticity {e_size:+.3f}, peak elasticity {e_peak:+.3f}")
    ranked = sorted(
        [l for l in lines if "elasticity " in l and "insufficient" not in l],
        key=lambda l: -abs(float(l.split("final-size elasticity ")[1].split(",")[0])),
    )
    if ranked:
        lines += ["", "Parameters ranked by |final-size elasticity|:"]
        lines += [f"  {idx + 1}. {line.split(':')[0]}" for idx, line in enumerate(ranked)]
    return lines


def _elasticity(up_value, down_value, base_value) -> float:
    if base_value == 0 or not math.isfinite(base_value):
        return float("nan")
    return (float(up_value) - float(down_value)) / float(base_value) / 0.2


# ----------------------------------------------------- latent period
def compare_latent_infectiousness(base_config=None) -> list[dict]:
    """Compare SEIR runs without and with infectiousness during the incubation period."""
    cfg = merge_config(SEIR_DEFAULTS, base_config)
    rows = []
    for with_latent in (False, True):
        run_cfg = dict(cfg)
        run_cfg["latent_infectiousness"] = 1.0 if with_latent else 0.0
        model = SEIRModel(run_cfg)
        result = model.run_simulation()
        metrics = outcome_metrics(result, model.N)
        rows.append({
            "with_latent_infectiousness": with_latent,
            "peak_infected": metrics["peak_infected"],
            "peak_day": metrics["peak_day"],
            "final_size": metrics["final_size"],
        })
    return rows


# ----------------------------------------------------- spatial study
def run_spatial_isolation_comparison(base_config=None, snapshot_callback=None) -> dict:
    """Run the spatial model with and without isolation strategies.

    The snapshot callback (if given) is attached only to the isolation run.

    Returns:
        dict scenario -> {"metrics": {...}, "history": {...}}
    """
    cfg = merge_config(SPATIAL_DEFAULTS, base_config)
    scenarios = {
        "with_isolation": (cfg, snapshot_callback),
        "without_isolation": (dict(cfg, v1=0.0, v2=0.0), None),
    }
    output = {}
    for name, (run_cfg, callback) in scenarios.items():
        model = SpatialBrownianModel(run_cfg)
        history = model.run_simulation(snapshot_callback=callback)
        output[name] = {
            "metrics": outcome_metrics(history, model.num_individuals),
            "history": history,
        }
    return output
