"""Parameter estimation for the SI, SIR and SEIR models.

Two optimisers are available:
* "least_squares": scipy.optimize.least_squares (trust-region reflective) on
  normalised residuals;
* "nelder_mead": scipy.optimize.minimize (Nelder-Mead) on the sum of squared
  normalised residuals, with parameters clipped to their bounds.

The estimation error reported is the root-mean-square error (RMSE) of the
fitted curves against the observed series.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Sequence

import numpy as np
from scipy.optimize import least_squares, minimize

from models.si_model import SIModel
from models.sir_model import SIRModel
from models.seir_model import SEIRModel
from validation import require_positive

logger = logging.getLogger(__name__)

METHODS = ("least_squares", "nelder_mead")


@dataclass
class EstimationResult:
    """Outcome of one parameter fit."""

    model: str
    method: str
    parameters: dict
    rmse: float
    sse: float
    success: bool
    fitted: dict = field(default_factory=dict)


def _prepare(series) -> np.ndarray:
    array = np.asarray(series, dtype=float)
    if array.ndim != 1 or array.size < 2:
        raise ValueError("observed series must be one-dimensional with at least 2 points")
    if not np.all(np.isfinite(array)):
        raise ValueError("observed series contains non-finite values")
    return array


def _scale(*arrays) -> float:
    peak = max(float(np.max(np.abs(a))) for a in arrays)
    return peak if peak > 0 else 1.0


def _optimise(residual_fn, x0, lower, upper, method: str):
    """Minimise the residual vector; returns (parameters, success flag)."""
    if method not in METHODS:
        raise ValueError(f"unknown estimation method {method!r}; choose from {METHODS}")
    x0 = np.clip(np.asarray(x0, dtype=float), lower, upper)

    def safe_residuals(params):
        values = residual_fn(params)
        return np.nan_to_num(values, nan=1e6, posinf=1e6, neginf=-1e6)

    if method == "least_squares":
        result = least_squares(safe_residuals, x0, bounds=(lower, upper), method="trf")
        return np.asarray(result.x, dtype=float), bool(result.success)

    def objective(params):
        clipped = np.clip(params, lower, upper)
        residuals = safe_residuals(clipped)
        return float(np.dot(residuals, residuals))

    result = minimize(objective, x0, method="Nelder-Mead",
                      options={"maxiter": 4000, "xatol": 1e-7, "fatol": 1e-10})
    return np.clip(result.x, lower, upper), bool(result.success)


def _make_result(model: str, method: str, parameters: dict, success: bool,
                 pairs: Sequence, fitted: dict) -> EstimationResult:
    """Build an EstimationResult from (observed, predicted) pairs."""
    squared = np.concatenate([(np.asarray(obs) - np.asarray(pred)) ** 2 for obs, pred in pairs])
    sse = float(np.sum(squared))
    rmse = float(np.sqrt(np.mean(squared)))
    return EstimationResult(model=model, method=method, parameters=parameters,
                            rmse=rmse, sse=sse, success=success, fitted=fitted)


def fit_si(observed_I, population: float, method: str = "least_squares") -> EstimationResult:
    """Estimate the SI transmission rate beta (with r = 1) from infectious counts."""
    obs_I = _prepare(observed_I)
    total = require_positive(population, "population")
    scale = _scale(obs_I)
    i0 = float(obs_I[0])
    days = obs_I.size - 1

    def simulate(params):
        model = SIModel({"N": total, "beta": float(params[0]), "r": 1.0,
                         "S0": total - i0, "I0": i0, "days": days, "dt": 1.0})
        return model.run_simulation()

    def residuals(params):
        return (simulate(params)["I"] - obs_I) / scale

    x, success = _optimise(residuals, [0.2], np.array([1e-6]), np.array([5.0]), method)
    fitted = simulate(x)
    return _make_result("SI", method, {"beta": float(x[0])}, success,
                        [(obs_I, fitted["I"])], {"I": fitted["I"]})


def fit_sir(observed_I, observed_R, population: float,
            method: str = "least_squares") -> EstimationResult:
    """Estimate beta and gamma of the SIR model from infectious and removed counts."""
    obs_I = _prepare(observed_I)
    obs_R = _prepare(observed_R)
    if obs_I.size != obs_R.size:
        raise ValueError("observed_I and observed_R must have the same length")
    total = require_positive(population, "population")
    scale = _scale(obs_I, obs_R)
    i0, r0 = float(obs_I[0]), float(obs_R[0])
    days = obs_I.size - 1

    def simulate(params):
        model = SIRModel({"N": total, "beta": float(params[0]), "gamma": float(params[1]),
                          "S0": None, "I0": i0, "R0": r0, "days": days, "dt": 1.0})
        return model.run_simulation()

    def residuals(params):
        out = simulate(params)
        return np.concatenate([(out["I"] - obs_I) / scale, (out["R"] - obs_R) / scale])

    x, success = _optimise(residuals, [0.2, 0.1],
                           np.array([1e-6, 1e-6]), np.array([5.0, 2.0]), method)
    fitted = simulate(x)
    beta, gamma = float(x[0]), float(x[1])
    parameters = {"beta": beta, "gamma": gamma, "R0": beta / gamma}
    return _make_result("SIR", method, parameters, success,
                        [(obs_I, fitted["I"]), (obs_R, fitted["R"])],
                        {"I": fitted["I"], "R": fitted["R"], "S": fitted["S"]})


def fit_seir(observed_E, observed_I, observed_R, population: float,
             method: str = "least_squares") -> EstimationResult:
    """Estimate beta (with r = 1), sigma and gamma of the SEIR model.

    The exposed series is used only to initialise E0; the fit uses the
    infectious and removed series, since exposed counts are derived.
    """
    obs_E = _prepare(observed_E)
    obs_I = _prepare(observed_I)
    obs_R = _prepare(observed_R)
    if not (obs_E.size == obs_I.size == obs_R.size):
        raise ValueError("observed series must have the same length")
    total = require_positive(population, "population")
    scale = _scale(obs_I, obs_R)
    e0, i0, r0 = float(obs_E[0]), float(obs_I[0]), float(obs_R[0])
    days = obs_I.size - 1

    def simulate(params):
        model = SEIRModel({"N": total, "beta": float(params[0]), "r": 1.0,
                           "sigma": float(params[1]), "gamma": float(params[2]),
                           "S0": None, "E0": e0, "I0": i0, "R0": r0,
                           "days": days, "dt": 1.0})
        return model.run_simulation()

    def residuals(params):
        out = simulate(params)
        return np.concatenate([(out["I"] - obs_I) / scale, (out["R"] - obs_R) / scale])

    x, success = _optimise(residuals, [0.5, 0.2, 0.1],
                           np.array([1e-6, 1e-3, 1e-3]), np.array([5.0, 2.0, 2.0]), method)
    fitted = simulate(x)
    parameters = {"beta": float(x[0]), "sigma": float(x[1]), "gamma": float(x[2]),
                  "R0_basic": float(x[0] / x[2])}
    return _make_result("SEIR", method, parameters, success,
                        [(obs_I, fitted["I"]), (obs_R, fitted["R"])],
                        {"E": fitted["E"], "I": fitted["I"], "R": fitted["R"]})
