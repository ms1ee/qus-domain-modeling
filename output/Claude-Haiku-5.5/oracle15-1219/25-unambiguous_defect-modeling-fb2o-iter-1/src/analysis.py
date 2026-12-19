"""Model evaluation, sensitivity, latent-period and spatial isolation analyses."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import EstimationOutcome, simulate_seir, simulate_sir

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")


@dataclass
class ModelEvaluation:
    """Prediction error of one model on one observed target."""

    model: str
    target: str
    mean_squared_error: float
    mean_absolute_error: float


def prediction_errors(observed: Sequence[float], predicted: Sequence[float]) -> Tuple[float, float]:
    """Return (MSE, MAE) between observed and predicted series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape or obs.size == 0:
        raise ValueError("observed and predicted series must be non-empty and equal in length")
    if not (np.all(np.isfinite(obs)) and np.all(np.isfinite(pred))):
        raise ValueError("series contain non-finite values")
    err = pred - obs
    return float(np.mean(err ** 2)), float(np.mean(np.abs(err)))


def evaluate_models(t, I_obs, R_obs, sir_outcome: EstimationOutcome,
                    seir_outcome: EstimationOutcome, N: float) -> List[ModelEvaluation]:
    """Compare SIR, SEIR and a naive persistence baseline on the observed data."""
    t_arr = np.asarray(t, dtype=float)
    i_obs = np.asarray(I_obs, dtype=float)
    r_obs = np.asarray(R_obs, dtype=float)
    evaluations: List[ModelEvaluation] = []

    i0, r0 = sir_outcome.initial_state
    sir_i, sir_r = simulate_sir(sir_outcome.parameters, N, i0, r0, t_arr)
    for target, obs, pred in (("infectious", i_obs, sir_i), ("removed", r_obs, sir_r)):
        mse, mae = prediction_errors(obs, pred)
        evaluations.append(ModelEvaluation("SIR", target, mse, mae))

    e0, i0, r0 = seir_outcome.initial_state
    _e, seir_i, seir_r = simulate_seir(seir_outcome.parameters, N, e0, i0, r0, t_arr)
    for target, obs, pred in (("infectious", i_obs, seir_i), ("removed", r_obs, seir_r)):
        mse, mae = prediction_errors(obs, pred)
        evaluations.append(ModelEvaluation("SEIR", target, mse, mae))

    persistence = np.concatenate([[i_obs[0]], i_obs[:-1]])
    mse, mae = prediction_errors(i_obs, persistence)
    evaluations.append(ModelEvaluation("Persistence baseline", "infectious", mse, mae))
    return evaluations


def _seir_metrics(config: Mapping[str, Any]) -> Dict[str, float]:
    """Key outputs of one SEIR run."""
    model = SEIRModel(dict(config))
    result = model.run_simulation()
    infectious = result["I"]
    peak_idx = int(np.argmax(infectious))
    return {
        "basic_reproduction_number": float(result["R0_basic"]),
        "peak_infectious": float(infectious[peak_idx]),
        "peak_day": float(result["time"][peak_idx]),
        "final_size_fraction": float(1.0 - result["S"][-1] / model.N),
        "final_recovered": float(result["R"][-1]),
    }


def sensitivity_analysis(seir_config: Mapping[str, Any], perturbation_percent: float,
                         csv_path) -> Tuple[pd.DataFrame, List[str]]:
    """Perturb beta, sigma, gamma and r by +/- a percentage and record outputs.

    Writes the CSV file and returns (DataFrame, summary lines). The summary
    ranks parameters by the elasticity of the peak infectious count.
    """
    p = float(perturbation_percent) / 100.0
    if not 0.0 < p < 1.0:
        raise ValueError("perturbation_percent must be between 0 and 100")
    base = _seir_metrics(seir_config)
    rows: List[Dict[str, Any]] = [{"parameter": "baseline", "factor": 1.0,
                                   "value": float("nan"), **base}]
    elasticities: Dict[str, Tuple[float, float]] = {}
    for name in SENSITIVITY_PARAMETERS:
        base_value = float(seir_config[name])
        outputs = {}
        for label, factor in (("minus", 1.0 - p), ("plus", 1.0 + p)):
            cfg = dict(seir_config)
            cfg[name] = base_value * factor
            metrics = _seir_metrics(cfg)
            outputs[label] = metrics
            rows.append({"parameter": name, "factor": round(factor, 4),
                         "value": base_value * factor, **metrics})
        denom_peak = max(abs(base["peak_infectious"]), 1e-12)
        denom_size = max(abs(base["final_size_fraction"]), 1e-12)
        elast_peak = ((outputs["plus"]["peak_infectious"] - outputs["minus"]["peak_infectious"])
                      / denom_peak) / (2.0 * p)
        elast_size = ((outputs["plus"]["final_size_fraction"] - outputs["minus"]["final_size_fraction"])
                      / denom_size) / (2.0 * p)
        elasticities[name] = (elast_peak, elast_size)

    df = pd.DataFrame(rows)
    csv_path = str(csv_path)
    df.to_csv(csv_path, index=False)
    logger.info("Sensitivity data written to %s", csv_path)

    lines = [f"Perturbation: +/- {perturbation_percent:.1f}% of each parameter",
             f"Baseline peak infectious: {base['peak_infectious']:.2f} "
             f"on day {base['peak_day']:.0f}",
             f"Baseline final size: {100 * base['final_size_fraction']:.2f}%",
             "", "Elasticities (relative output change per relative input change):"]
    ranking = sorted(elasticities.items(), key=lambda kv: abs(kv[1][0]), reverse=True)
    for name, (e_peak, e_size) in ranking:
        lines.append(f"  {name:<6} peak-infectious elasticity = {e_peak:+.3f}, "
                     f"final-size elasticity = {e_size:+.3f}")
    if ranking:
        lines.append(f"Most influential parameter on peak infections: {ranking[0][0]}")
    return df, lines


def latent_period_comparison(seir_config: Mapping[str, Any],
                             latent_infectiousness: float) -> List[Dict[str, Any]]:
    """Compare SEIR outcomes without and with infectiousness during incubation."""
    rows: List[Dict[str, Any]] = []
    for label, k in (("no_latent_infectiousness", 0.0),
                     ("latent_infectiousness", float(latent_infectiousness))):
        cfg = dict(seir_config)
        cfg["latent_infectiousness"] = k
        rows.append({"scenario": label, "latent_infectiousness": k, **_seir_metrics(cfg)})
    return rows


def spatial_isolation_strategies(spatial_config: Mapping[str, Any],
                                 seeds: Sequence[int] = (42, 43)) -> List[Dict[str, Any]]:
    """Run the spatial model under four isolation strategies and average over seeds."""
    v1 = float(spatial_config["v1"])
    v2 = float(spatial_config["v2"])
    strategies = [
        ("no_isolation", 0.0, 0.0),
        ("exposed_isolation_only", v1, 0.0),
        ("infectious_isolation_only", 0.0, v2),
        ("combined_isolation", v1, v2),
    ]
    rows: List[Dict[str, Any]] = []
    for name, rate_e, rate_i in strategies:
        peaks, peak_days, attacks, max_isolated = [], [], [], []
        for seed in seeds:
            cfg = dict(spatial_config)
            cfg.update({"v1": rate_e, "v2": rate_i, "seed": int(seed)})
            model = SpatialBrownianModel(cfg)
            res = model.run_simulation()
            infectious = res["I"]
            peak_idx = int(np.argmax(infectious))
            peaks.append(float(infectious[peak_idx]))
            peak_days.append(float(res["time"][peak_idx]))
            attacks.append(float(1.0 - res["S"][-1] / model.population_count))
            max_isolated.append(float(np.max(res["isolated"])))
        rows.append({
            "strategy": name,
            "exposed_isolation_rate": rate_e,
            "infectious_isolation_rate": rate_i,
            "mean_peak_infectious": float(np.mean(peaks)),
            "mean_peak_day": float(np.mean(peak_days)),
            "mean_attack_rate": float(np.mean(attacks)),
            "mean_max_isolated": float(np.mean(max_isolated)),
            "runs": len(seeds),
        })
    return rows
