"""Model evaluation: prediction errors, sensitivity, latent-period and isolation studies."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence

import numpy as np
import pandas as pd

from models.isolation_seir_model import DEFAULT_CONFIG as ISOLATION_DEFAULTS
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import EstimationResult, seir_trajectory, sir_trajectory

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")
PERTURBATION_RATIOS = (-0.2, -0.1, 0.1, 0.2)

ISOLATION_STRATEGIES = {
    "no_isolation": {"v1": 0.0, "v2": 0.0},
    "exposed_isolation_only": {"v1": 1.0 / 5.0, "v2": 0.0},
    "infectious_isolation_only": {"v1": 0.0, "v2": 1.0 / 3.0},
    "combined_isolation": {"v1": 1.0 / 5.0, "v2": 1.0 / 3.0},
}


@dataclass
class ModelComparisonEntry:
    """Prediction error of one model against observed infectious counts."""

    model: str
    mse: float
    mae: float


@dataclass
class LatentPeriodComparison:
    """Peak infectiousness with and without infectious incubation period."""

    peak_infectious_with_latent: float
    peak_infectious_without_latent: float
    peak_day_with_latent: int
    peak_day_without_latent: int
    final_size_with_latent: float
    final_size_without_latent: float


# ---------------------------------------------------------------- prediction errors
def compute_mse_mae(observed, predicted) -> tuple:
    """Return (MSE, MAE) over finite paired observations."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: observed {obs.shape} vs predicted {pred.shape}")
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not mask.any():
        raise ValueError("no finite observation/prediction pairs available")
    error = pred[mask] - obs[mask]
    return float(np.mean(error ** 2)), float(np.mean(np.abs(error)))


def sir_predictions(result: EstimationResult, population: float, initial, n_points: int) -> np.ndarray:
    """Infectious curve predicted by the fitted SIR model."""
    times = np.arange(n_points, dtype=float)
    traj = sir_trajectory(result.fitted_beta, result.fitted_gamma, population, initial, times)
    return traj[:, 1]


def seir_predictions(result: EstimationResult, population: float, initial, n_points: int) -> np.ndarray:
    """Infectious curve predicted by the fitted SEIR model (initial = S, E, I, R)."""
    times = np.arange(n_points, dtype=float)
    traj = seir_trajectory(result.fitted_beta, result.fitted_sigma, result.fitted_gamma,
                           population, initial, times)
    return traj[:, 2]


def persistence_predictions(observed) -> np.ndarray:
    """Naive one-step-ahead baseline: tomorrow equals today."""
    obs = np.asarray(observed, dtype=float)
    pred = np.empty_like(obs)
    pred[0] = obs[0]
    pred[1:] = obs[:-1]
    return pred


def compare_predictions(observed, predictions: Mapping[str, np.ndarray]) -> List[ModelComparisonEntry]:
    """Compute MSE and MAE for every model; entries are sorted by MSE."""
    entries = []
    for name, pred in predictions.items():
        mse, mae = compute_mse_mae(observed, pred)
        entries.append(ModelComparisonEntry(name, mse, mae))
    return sorted(entries, key=lambda e: e.mse)


def write_model_comparison(path, entries: Sequence[ModelComparisonEntry], population: float,
                           n_points: int, source: str) -> str:
    """Write results/model_comparison.txt."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Model prediction comparison (infectious cases)",
        "=============================================",
        f"source data: {source}",
        f"population N: {population:.0f}",
        f"points compared: {n_points}",
        "",
        f"{'model':<20}{'MSE':>20}{'MAE':>20}",
    ]
    for entry in entries:
        lines.append(f"{entry.model:<20}{entry.mse:>20.4f}{entry.mae:>20.4f}")
    if entries:
        lines += ["", f"most accurate model (lowest MSE): {entries[0].model}"]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(out)


# ---------------------------------------------------------------- sensitivity
def _relative_change(new: float, base: float) -> float:
    if base == 0 or not np.isfinite(base):
        return float("nan")
    return (new - base) / base


def _seir_outputs(config: Mapping) -> dict:
    model = SEIRModel(dict(config))
    result = model.run_simulation()
    infectious = result["I"]
    return {
        "peak_infectious": float(infectious.max()),
        "peak_day": int(np.argmax(infectious)),
        "final_size": float(result["R"][-1] / model.N),
    }


def run_sensitivity_analysis(
    base_config: Optional[Mapping] = None,
    parameters: Sequence[str] = SENSITIVITY_PARAMETERS,
    ratios: Sequence[float] = PERTURBATION_RATIOS,
) -> pd.DataFrame:
    """One-at-a-time sensitivity of SEIR peak infectiousness and final size.

    normalized_sensitivity = relative change of the output / perturbation ratio.
    """
    base = dict(SEIR_DEFAULTS)
    base.update(base_config or {})
    base_out = _seir_outputs(base)
    rows = [{
        "parameter": "baseline", "base_value": np.nan, "perturbation_ratio": 0.0,
        "perturbed_value": np.nan, "peak_infectious": base_out["peak_infectious"],
        "peak_day": base_out["peak_day"], "final_size": base_out["final_size"],
        "relative_change_peak": 0.0, "relative_change_final_size": 0.0,
        "normalized_sensitivity_peak": 0.0, "normalized_sensitivity_final_size": 0.0,
    }]
    for name in parameters:
        base_value = float(base[name])
        if base_value == 0.0:
            logger.warning("skipping sensitivity of %s: base value is zero", name)
            continue
        for ratio in ratios:
            cfg = dict(base)
            perturbed = base_value * (1.0 + ratio)
            cfg[name] = perturbed
            out = _seir_outputs(cfg)
            rel_peak = _relative_change(out["peak_infectious"], base_out["peak_infectious"])
            rel_final = _relative_change(out["final_size"], base_out["final_size"])
            rows.append({
                "parameter": name,
                "base_value": base_value,
                "perturbation_ratio": ratio,
                "perturbed_value": perturbed,
                "peak_infectious": out["peak_infectious"],
                "peak_day": out["peak_day"],
                "final_size": out["final_size"],
                "relative_change_peak": rel_peak,
                "relative_change_final_size": rel_final,
                "normalized_sensitivity_peak": rel_peak / ratio if ratio else float("nan"),
                "normalized_sensitivity_final_size": rel_final / ratio if ratio else float("nan"),
            })
    return pd.DataFrame(rows)


def write_sensitivity_summary(path, table: pd.DataFrame) -> str:
    """Write a ranked summary of parameter sensitivities."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    perturbed = table[table["parameter"] != "baseline"].copy()
    lines = ["Sensitivity analysis summary (SEIR model)", "=======================================",
             "Metric: normalized sensitivity = relative output change / relative parameter change", ""]
    if perturbed.empty:
        lines.append("no perturbed runs were performed")
    else:
        grouped = perturbed.assign(
            abs_peak=perturbed["normalized_sensitivity_peak"].abs(),
            abs_final=perturbed["normalized_sensitivity_final_size"].abs(),
        ).groupby("parameter")[["abs_peak", "abs_final"]].mean()
        ranked = grouped.sort_values("abs_peak", ascending=False)
        lines.append(f"{'parameter':<12}{'|S| peak':>14}{'|S| final size':>18}")
        for name, row in ranked.iterrows():
            lines.append(f"{name:<12}{row['abs_peak']:>14.4f}{row['abs_final']:>18.4f}")
        most = ranked.index[0]
        lines += ["", f"most influential parameter on peak infectiousness: {most}"]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(out)


# ---------------------------------------------------------------- latent period
def latent_period_comparison(base_config: Optional[Mapping] = None) -> LatentPeriodComparison:
    """Compare SEIR runs without and with infectiousness during the incubation period."""
    base = dict(SEIR_DEFAULTS)
    base.update(base_config or {})
    results = {}
    for flag in (False, True):
        model = SEIRModel(dict(base, latent_infectious=flag))
        results[flag] = (model.run_simulation(), model.N)
    (res_without, n_without), (res_with, n_with) = results[False], results[True]
    return LatentPeriodComparison(
        peak_infectious_with_latent=float(res_with["I"].max()),
        peak_infectious_without_latent=float(res_without["I"].max()),
        peak_day_with_latent=int(np.argmax(res_with["I"])),
        peak_day_without_latent=int(np.argmax(res_without["I"])),
        final_size_with_latent=float(res_with["R"][-1] / n_with),
        final_size_without_latent=float(res_without["R"][-1] / n_without),
    )


def write_latent_period_comparison(path, comparison: LatentPeriodComparison) -> str:
    """Write results/latent_period_comparison.txt."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    c = comparison
    ratio = (c.peak_infectious_with_latent / c.peak_infectious_without_latent
             if c.peak_infectious_without_latent > 0 else float("nan"))
    lines = [
        "Latent-period infectiousness comparison (SEIR)",
        "==============================================",
        f"{'quantity':<36}{'without latent':>18}{'with latent':>16}",
        f"{'peak infectious (persons)':<36}{c.peak_infectious_without_latent:>18.2f}{c.peak_infectious_with_latent:>16.2f}",
        f"{'peak day':<36}{c.peak_day_without_latent:>18d}{c.peak_day_with_latent:>16d}",
        f"{'final size (fraction of N)':<36}{c.final_size_without_latent:>18.4f}{c.final_size_with_latent:>16.4f}",
        "",
        f"peak ratio (with / without latent infectiousness): {ratio:.4f}",
    ]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(out)


# ---------------------------------------------------------------- isolation
def compare_isolation_measures(config: Optional[Mapping] = None) -> dict:
    """Solve the isolation SEIR model with and without isolation transitions.

    The baseline sets q, lambda_val and alpha to zero (no isolation of
    susceptible or exposed individuals).
    """
    cfg = dict(ISOLATION_DEFAULTS)
    cfg.update(config or {})
    baseline_cfg = dict(cfg, q=0.0, lambda_val=0.0, alpha=0.0)
    isolated_model = IsolationSEIRModel(cfg)
    isolated = isolated_model.solve_ode()
    baseline_model = IsolationSEIRModel(baseline_cfg)
    baseline = baseline_model.solve_ode()
    n = float(isolated_model.N)
    peak_base = float(baseline["I"].max())
    peak_iso = float(isolated["I"].max())
    reduction = (peak_base - peak_iso) / peak_base * 100.0 if peak_base > 0 else float("nan")
    summary = {
        "peak_infectious_baseline": peak_base,
        "peak_infectious_isolated": peak_iso,
        "peak_day_baseline": int(np.argmax(baseline["I"])),
        "peak_day_isolated": int(np.argmax(isolated["I"])),
        "peak_reduction_percent": reduction,
        "cumulative_infected_baseline": float(n - baseline["S"][-1] - baseline["Sq"][-1]),
        "cumulative_infected_isolated": float(n - isolated["S"][-1] - isolated["Sq"][-1]),
        "final_hospitalized_isolated": float(isolated["H"][-1]),
    }
    return {"baseline": baseline, "isolated": isolated, "summary": summary}


# ---------------------------------------------------------------- spatial
def run_spatial_strategies(base_config: Optional[Mapping] = None,
                           strategies: Mapping[str, Mapping] = ISOLATION_STRATEGIES) -> Dict[str, dict]:
    """Run the spatial model under each isolation strategy and summarise the outcome."""
    from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULTS

    base = dict(SPATIAL_DEFAULTS)
    base.update(base_config or {})
    summaries: Dict[str, dict] = {}
    for name, strategy in strategies.items():
        cfg = dict(base, v1=strategy["v1"], v2=strategy["v2"])
        model = SpatialBrownianModel(cfg)
        result = model.run_simulation()
        population = float(model.num_individuals)
        summaries[name] = {
            "peak_infectious": float(result["I"].max()),
            "peak_day": int(np.argmax(result["I"])),
            "total_infected": float(population - result["S"][-1]),
            "max_isolated": float(result["isolated"].max()),
        }
    return summaries
