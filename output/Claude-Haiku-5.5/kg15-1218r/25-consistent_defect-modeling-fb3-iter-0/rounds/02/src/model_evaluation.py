"""Model evaluation: prediction errors, sensitivity, latent-period and isolation analysis."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple, Union

import numpy as np
import pandas as pd

from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import FitResult
from reporting import write_lines

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")


@dataclass
class PredictionMetric:
    """MSE and MAE of one model for one target variable."""

    model: str
    target: str
    mse: float
    mae: float


def compute_prediction_metrics(observed: Sequence[float],
                               predicted: Sequence[float]) -> Tuple[float, float]:
    """Return (MSE, MAE) between observed and predicted series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    n = min(len(obs), len(pred))
    if n == 0:
        raise ValueError("cannot compute metrics on empty series")
    diff = pred[:n] - obs[:n]
    return float(np.mean(diff ** 2)), float(np.mean(np.abs(diff)))


def compare_models(time: np.ndarray, I_obs: np.ndarray, R_obs: np.ndarray,
                   fits: Dict[str, FitResult],
                   output_path: Union[str, Path]) -> List[PredictionMetric]:
    """Compare fitted SIR/SEIR trajectories with observed data and write a report."""
    metrics: List[PredictionMetric] = []
    for name, fit in fits.items():
        mse_i, mae_i = compute_prediction_metrics(I_obs, fit.trajectory["I"])
        mse_r, mae_r = compute_prediction_metrics(R_obs, fit.trajectory["R"])
        metrics.append(PredictionMetric(name, "I (active cases)", mse_i, mae_i))
        metrics.append(PredictionMetric(name, "R (removed)", mse_r, mae_r))

    lines = ["Model prediction accuracy (fitted trajectories vs. observed data)",
             "=" * 66,
             f"{'Model':<8}{'Target':<20}{'MSE':>22}{'MAE':>16}"]
    for m in metrics:
        lines.append(f"{m.model:<8}{m.target:<20}{m.mse:>22.4e}{m.mae:>16.4f}")
    mean_mse = {name: np.mean([m.mse for m in metrics if m.model == name]) for name in fits}
    if mean_mse:
        best = min(mean_mse, key=mean_mse.get)
        lines.append("")
        lines.append(f"Best model by mean MSE: {best}")
    write_lines(output_path, lines)
    return metrics


def _summarize_run(result: Dict[str, np.ndarray], population: float) -> Dict[str, float]:
    infected = result["I"]
    return {
        "peak_I": float(np.max(infected)),
        "peak_day": float(np.argmax(infected)),
        "final_R": float(result["R"][-1]),
        "total_infected": float(population - result["S"][-1]),
    }


def _relative_change(new: float, base: float) -> float:
    return (new - base) / max(abs(base), 1e-12)


def run_sensitivity_analysis(base_config: Optional[Dict], perturbation: float,
                             csv_path: Union[str, Path],
                             summary_path: Union[str, Path]) -> pd.DataFrame:
    """One-at-a-time sensitivity of the SEIR model to +/- perturbation of each parameter."""
    if perturbation <= 0:
        raise ValueError("perturbation must be positive")
    base_cfg = {**SEIR_DEFAULTS, **(base_config or {})}
    base_model = SEIRModel(base_cfg)
    base_metrics = _summarize_run(base_model.run_simulation(), base_model.N)
    rows = []
    for name in SENSITIVITY_PARAMETERS:
        baseline = float(base_cfg[name])
        for direction in (-1.0, 1.0):
            value = baseline * (1.0 + direction * perturbation)
            cfg = dict(base_cfg)
            cfg[name] = value
            model = SEIRModel(cfg)
            metrics = _summarize_run(model.run_simulation(), model.N)
            peak_change = _relative_change(metrics["peak_I"], base_metrics["peak_I"])
            total_change = _relative_change(metrics["total_infected"], base_metrics["total_infected"])
            rel_input = direction * perturbation
            rows.append({
                "parameter": name,
                "perturbation": rel_input,
                "baseline_value": baseline,
                "perturbed_value": value,
                "peak_I": metrics["peak_I"],
                "peak_day": metrics["peak_day"],
                "final_R": metrics["final_R"],
                "total_infected": metrics["total_infected"],
                "peak_change_pct": 100.0 * peak_change,
                "total_infected_change_pct": 100.0 * total_change,
                "peak_elasticity": peak_change / rel_input,
                "total_elasticity": total_change / rel_input,
            })
    df = pd.DataFrame(rows)
    Path(csv_path).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_path, index=False)

    ranking = (df.assign(abs_el=lambda d: d["total_elasticity"].abs())
                 .groupby("parameter")["abs_el"].mean()
                 .sort_values(ascending=False))
    lines = ["Sensitivity analysis summary (SEIR model)",
             "=" * 42,
             f"Perturbation: +/-{perturbation:.0%} of each baseline parameter",
             f"Baseline peak infectious count: {base_metrics['peak_I']:.2f}",
             f"Baseline total infected: {base_metrics['total_infected']:.2f}",
             "",
             "Parameters ranked by mean |elasticity| of total infections:"]
    for rank, (name, value) in enumerate(ranking.items(), start=1):
        lines.append(f"  {rank}. {name:<6} mean |elasticity| = {value:.4f}")
    write_lines(summary_path, lines)
    return df


def compare_latent_period(base_config: Optional[Dict],
                          output_path: Union[str, Path]) -> Dict[str, Dict[str, float]]:
    """Compare SEIR with and without infectiousness during the latent period."""
    base_cfg = {**SEIR_DEFAULTS, **(base_config or {})}
    results: Dict[str, Dict[str, float]] = {}
    for label, flag in (("no latent infectiousness", False), ("latent infectiousness", True)):
        cfg = dict(base_cfg)
        cfg["latent_infectiousness"] = flag
        model = SEIRModel(cfg)
        res = model.run_simulation()
        results[label] = {
            **_summarize_run(res, model.N),
            "R0": float(res["R0_basic"]),
        }
    off = results["no latent infectiousness"]
    on = results["latent infectiousness"]
    lines = ["Latent-period infectiousness comparison (SEIR model)",
             "=" * 52,
             f"{'Scenario':<28}{'R0':>8}{'peak I':>12}{'peak day':>10}{'final R':>12}{'total inf.':>12}"]
    for label, vals in results.items():
        lines.append(f"{label:<28}{vals['R0']:>8.3f}{vals['peak_I']:>12.2f}"
                     f"{vals['peak_day']:>10.0f}{vals['final_R']:>12.2f}{vals['total_infected']:>12.2f}")
    lines.append("")
    lines.append(f"Change in peak infectious count: {_relative_change(on['peak_I'], off['peak_I']):+.2%}")
    lines.append(f"Change in total infections:      {_relative_change(on['total_infected'], off['total_infected']):+.2%}")
    write_lines(output_path, lines)
    return results


def analyze_spatial_isolation(config: Dict, strategies: Dict[str, Dict]) -> List[Dict[str, float]]:
    """Run the spatial model under several isolation strategies and compare results."""
    rows = []
    for label, overrides in strategies.items():
        cfg = {**config, **overrides}
        model = SpatialBrownianModel(cfg)
        hist = model.run_simulation()
        rows.append({
            "strategy": label,
            "v1": float(cfg["v1"]),
            "v2": float(cfg["v2"]),
            "peak_infectious": float(np.max(hist["I"])),
            "total_infected": float(model.num_individuals - hist["S"][-1]),
            "peak_isolated": float(np.max(hist["isolated"])),
            "final_recovered": float(hist["R"][-1]),
        })
    return rows
