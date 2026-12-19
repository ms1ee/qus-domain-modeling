"""Model evaluation: prediction errors, sensitivity, latent-period infectiousness,
and isolation strategy comparison."""

from __future__ import annotations

import logging
import math
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import numpy as np
import pandas as pd

from models.common import integrate
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import estimate_all

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma")
ISOLATION_STRATEGIES: Dict[str, Dict[str, float]] = {
    "no_isolation": {"v1": 0.0, "v2": 0.0},
    "exposed_isolation_only": {"v1": 1.0 / 5.0, "v2": 0.0},
    "infectious_isolation_only": {"v1": 0.0, "v2": 1.0 / 3.0},
    "combined_isolation": {"v1": 1.0 / 5.0, "v2": 1.0 / 3.0},
}


def _paired(y_true: Any, y_pred: Any) -> Tuple[np.ndarray, np.ndarray]:
    """Return finite, equally shaped arrays.

    Raises:
        ValueError: on shape mismatch, empty input or non-finite values.
    """
    a = np.asarray(y_true, dtype=float)
    b = np.asarray(y_pred, dtype=float)
    if a.shape != b.shape or a.size == 0:
        raise ValueError("prediction and observation must have the same non-zero shape")
    if not (np.all(np.isfinite(a)) and np.all(np.isfinite(b))):
        raise ValueError("prediction and observation must be finite")
    return a, b


def mean_squared_error(y_true: Any, y_pred: Any) -> float:
    """Mean squared error between observations and predictions."""
    a, b = _paired(y_true, y_pred)
    return float(np.mean((a - b) ** 2))


def mean_absolute_error(y_true: Any, y_pred: Any) -> float:
    """Mean absolute error between observations and predictions."""
    a, b = _paired(y_true, y_pred)
    return float(np.mean(np.abs(a - b)))


def predict_with_fit(fit: Mapping[str, Any], observed: Mapping[str, Any],
                     population: float) -> Dict[str, np.ndarray]:
    """Simulate a fitted model from the first observed state over the observation window.

    Returns:
        Dict with "I" (and "R" for SIR/SEIR) arrays aligned with ``observed``.

    Raises:
        ValueError: for unknown models or series shorter than two points.
    """
    params = fit["parameters"]
    i_series = np.asarray(observed["I"], dtype=float)
    days = i_series.size - 1
    if days < 1:
        raise ValueError("at least two observations are needed for a prediction")
    i0 = float(i_series[0])
    r0 = float(observed["R"][0])
    e0 = float(observed["E"][0])
    s0_observed = float(observed["S"][0])
    name = fit["model"]
    if name == "SI":
        cfg = {"N": s0_observed + i0, "beta": params["beta_r"], "r": 1.0,
               "S0": s0_observed, "I0": i0, "days": days, "dt": 1.0}
        return {"I": SIModel(cfg).run_simulation()["I"]}
    if name == "SIR":
        cfg = {"N": population, "beta": params["beta"], "gamma": params["gamma"],
               "S0": population - i0 - r0, "I0": i0, "R0": r0, "days": days, "dt": 1.0}
        out = SIRModel(cfg).run_simulation()
        return {"I": out["I"], "R": out["R"]}
    if name == "SEIR":
        cfg = {"N": population, "beta": params["beta"], "sigma": params["sigma"],
               "gamma": params["gamma"], "S0": population - e0 - i0 - r0,
               "E0": e0, "I0": i0, "R0": r0, "days": days, "dt": 1.0}
        out = SEIRModel(cfg).run_simulation()
        return {"I": out["I"], "R": out["R"]}
    raise ValueError(f"unknown model {name!r}")


def _metric_rows(model: str, scenario: str, observed: Mapping[str, Any],
                 predicted: Mapping[str, np.ndarray]) -> List[Dict[str, Any]]:
    """MSE and MAE for each predicted target, excluding the shared initial day."""
    rows: List[Dict[str, Any]] = []
    for target, values in predicted.items():
        truth = np.asarray(observed[target], dtype=float)[1:]
        pred = np.asarray(values, dtype=float)[1:]
        rows.append({
            "model": model,
            "scenario": scenario,
            "target": target,
            "MSE": mean_squared_error(truth, pred),
            "MAE": mean_absolute_error(truth, pred),
            "n_points": int(truth.size),
        })
    return rows


def compare_models(observed: Mapping[str, Any], population: float,
                   fits: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """In-sample prediction errors of every fitted model."""
    rows: List[Dict[str, Any]] = []
    for fit in fits:
        predicted = predict_with_fit(fit, observed, population)
        rows.extend(_metric_rows(fit["model"], "in_sample", observed, predicted))
    return rows


def holdout_evaluation(observed: Mapping[str, Any], population: float,
                       train_fraction: float = 0.8) -> List[Dict[str, Any]]:
    """Fit on the first ``train_fraction`` of the data and predict the remainder.

    Raises:
        ValueError: if the fraction is invalid or the series is too short.
    """
    n = len(observed["I"])
    if not 0.0 < train_fraction < 1.0:
        raise ValueError("train_fraction must be between 0 and 1")
    split = int(math.floor(n * train_fraction))
    if split < 5 or n - split < 2:
        raise ValueError("series too short for hold-out evaluation")
    arrays = {k: np.asarray(v, dtype=float) for k, v in observed.items()}
    train = {k: v[:split] for k, v in arrays.items()}
    tail = {k: v[split - 1:] for k, v in arrays.items()}
    rows: List[Dict[str, Any]] = []
    for fit in estimate_all(train, population):
        predicted = predict_with_fit(fit, tail, population)
        rows.extend(_metric_rows(fit["model"], "holdout", tail, predicted))
    return rows


def _trapezoid(y: np.ndarray, x: np.ndarray) -> float:
    """Trapezoidal integral of y over x."""
    return float(np.sum((y[1:] + y[:-1]) * np.diff(x)) / 2.0)


def _seir_metrics(config: Mapping[str, Any]) -> Dict[str, float]:
    """Summary metrics of one SEIR run."""
    model = SEIRModel(dict(config))
    res = model.run_simulation()
    t, i_curve, s_curve = res["time"], res["I"], res["S"]
    peak_idx = int(np.argmax(i_curve))
    return {
        "R0_basic": float(res["R0_basic"]),
        "peak_infected": float(i_curve[peak_idx]),
        "peak_day": float(t[peak_idx]),
        "cumulative_infections": float(model.N - s_curve[-1]),
        "infection_burden": _trapezoid(i_curve, t),
    }


def sensitivity_analysis(base_config: Mapping[str, Any],
                         perturbations: Sequence[float] = (-0.2, -0.1, 0.1, 0.2),
                         elasticity_step: float = 0.1
                         ) -> Tuple[List[Dict[str, Any]], Dict[str, Dict[str, float]]]:
    """One-at-a-time sensitivity of SEIR outputs to beta, sigma and gamma.

    Returns:
        (rows, elasticities): rows for every perturbation, and elasticities
        of "infection_burden" and "peak_infected" with respect to each parameter.

    Raises:
        ValueError: if elasticity_step is not in (0, 1).
    """
    if not 0.0 < elasticity_step < 1.0:
        raise ValueError("elasticity_step must be in (0, 1)")
    rows: List[Dict[str, Any]] = []
    elasticities: Dict[str, Dict[str, float]] = {"infection_burden": {}, "peak_infected": {}}
    for param in SENSITIVITY_PARAMETERS:
        base_value = float(base_config[param])
        base_metrics: Dict[str, float] = {}
        for rel in (0.0, *perturbations):
            cfg = dict(base_config)
            cfg[param] = base_value * (1.0 + rel)
            metrics = _seir_metrics(cfg)
            if rel == 0.0:
                base_metrics = metrics
            rows.append({"parameter": param, "relative_change": rel,
                         "value": cfg[param], **metrics})
        plus_cfg = dict(base_config)
        minus_cfg = dict(base_config)
        plus_cfg[param] = base_value * (1.0 + elasticity_step)
        minus_cfg[param] = base_value * (1.0 - elasticity_step)
        plus = _seir_metrics(plus_cfg)
        minus = _seir_metrics(minus_cfg)
        for metric in elasticities:
            base_y = base_metrics[metric]
            if base_y == 0:
                elasticities[metric][param] = float("nan")
            else:
                elasticities[metric][param] = (
                    (plus[metric] - minus[metric]) / (2.0 * elasticity_step * base_y))
    return rows, elasticities


def save_sensitivity_csv(rows: Sequence[Mapping[str, Any]], path: str) -> None:
    """Write sensitivity rows to CSV."""
    frame = pd.DataFrame(list(rows))
    frame.to_csv(path, index=False, float_format="%.6g")


def _latent_rhs(beta: float, sigma: float, gamma: float, population: float,
                factor: float):
    """SEIR right-hand side where exposed individuals transmit with weight ``factor``."""
    def rhs(t: float, y: np.ndarray) -> np.ndarray:
        s, e, i, r = y
        force = beta * s * (i + factor * e) / population
        return np.array([-force, force - sigma * e, sigma * e - gamma * i, gamma * i])
    return rhs


def latent_period_comparison(base_config: Mapping[str, Any],
                             factors: Sequence[float] = (0.0, 0.25, 0.5, 1.0)
                             ) -> List[Dict[str, Any]]:
    """Compare SEIR outcomes when exposed individuals are infectious with weight ``factor``.

    factor = 0 reproduces the standard SEIR model (no infectiousness during incubation).

    Raises:
        ValueError: if any factor is negative or the base configuration is invalid.
    """
    model = SEIRModel(dict(base_config))
    if any(f < 0 for f in factors):
        raise ValueError("infectiousness factors must be non-negative")
    y0 = [model.S0, model.E0, model.I0, model.R0]
    rows: List[Dict[str, Any]] = []
    baseline_burden = None
    for factor in factors:
        rhs = _latent_rhs(model.beta, model.sigma, model.gamma, model.N, float(factor))
        traj = integrate(rhs, y0, model.days, model.dt)
        t = np.arange(model.days + 1, dtype=float)
        i_curve = traj[:, 2]
        burden = _trapezoid(i_curve, t)
        if baseline_burden is None:
            baseline_burden = burden
        peak_idx = int(np.argmax(i_curve))
        rows.append({
            "infectious_factor_E": float(factor),
            "peak_infected": float(i_curve[peak_idx]),
            "peak_day": float(t[peak_idx]),
            "cumulative_infections": float(model.N - traj[-1, 0]),
            "infection_burden": burden,
            "final_recovered": float(traj[-1, 3]),
            "burden_difference_vs_standard": burden - baseline_burden,
        })
    return rows


def isolation_strategy_comparison(spatial_config: Mapping[str, Any],
                                  seeds: Sequence[int] = (1, 2, 3)) -> List[Dict[str, Any]]:
    """Average outcomes of the spatial model under each isolation strategy over several seeds.

    Raises:
        ValueError: if no seeds are given.
    """
    if not seeds:
        raise ValueError("at least one seed is required")
    n_people = int(spatial_config["num_individuals"])
    rows: List[Dict[str, Any]] = []
    for name, overrides in ISOLATION_STRATEGIES.items():
        peaks, peak_days, cumulative = [], [], []
        for seed in seeds:
            np.random.seed(int(seed))
            cfg = dict(spatial_config)
            cfg.update(overrides)
            res = SpatialBrownianModel(cfg).run_simulation()
            peak_idx = int(np.argmax(res["I"]))
            peaks.append(float(res["I"][peak_idx]))
            peak_days.append(float(res["time"][peak_idx]))
            cumulative.append(float(n_people - res["S"][-1]))
        rows.append({
            "strategy": name,
            "v1": overrides["v1"],
            "v2": overrides["v2"],
            "mean_peak_infected": float(np.mean(peaks)),
            "mean_peak_day": float(np.mean(peak_days)),
            "mean_cumulative_infections": float(np.mean(cumulative)),
            "std_cumulative_infections": float(np.std(cumulative)),
            "replicates": len(seeds),
        })
    return rows


def summarize_isolation_effect(baseline: Mapping[str, np.ndarray],
                               treated: Mapping[str, np.ndarray],
                               population: float) -> Dict[str, float]:
    """Peak and cumulative reductions in infections due to isolation."""
    peak_b = float(np.max(baseline["I"]))
    peak_t = float(np.max(treated["I"]))
    cum_b = float(population - baseline["S"][-1])
    cum_t = float(population - treated["S"][-1])
    return {
        "baseline_peak_infected": peak_b,
        "isolation_peak_infected": peak_t,
        "peak_reduction_pct": 100.0 * (peak_b - peak_t) / peak_b if peak_b > 0 else float("nan"),
        "baseline_cumulative_infections": cum_b,
        "isolation_cumulative_infections": cum_t,
        "cumulative_reduction_pct": 100.0 * (cum_b - cum_t) / cum_b if cum_b > 0 else float("nan"),
    }
