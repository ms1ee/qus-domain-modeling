"""Parameter estimation for the SIR and SEIR models fitted to observed data.

Two optimisation algorithms are applied to each model:
    * least_squares (trust-region reflective) - also yields standard errors
      from the Jacobian;
    * Nelder-Mead simplex on the sum of squared residuals.

Residuals use the infectious and recovered series (scaled by their maxima).
The SEIR fit uses the effective transmission rate beta_eff = beta * r (r fixed to 1).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares, minimize

from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from reporting import write_lines

logger = logging.getLogger(__name__)

# Internal integration step: a smaller step keeps RK4 stable for fitted rates.
FIT_DT = 0.25


@dataclass
class EstimationResult:
    """Result of one fit with one algorithm."""

    model_name: str
    method: str
    parameters: dict
    errors: dict
    normalised_rmse: float
    sse: float
    success: bool
    message: str = ""
    derived: dict = field(default_factory=dict)


# ---------------------------------------------------------------- helpers
def _check_observed(observed: dict) -> None:
    for key in ("S", "E", "I", "R"):
        if key not in observed:
            raise ValueError(f"observed data is missing series '{key}'")
    length = len(observed["I"])
    if length < 3:
        raise ValueError("at least three observations are needed for parameter estimation")


def _scaled_residuals(predicted: dict, observed: dict, keys) -> np.ndarray:
    """Concatenate residuals of the requested series, each scaled by its maximum."""
    parts = []
    for key in keys:
        scale = max(float(np.max(np.abs(observed[key]))), 1.0)
        parts.append((np.asarray(predicted[key], dtype=float) - observed[key]) / scale)
    return np.concatenate(parts)


def _sir_residuals(params, observed: dict, population: float) -> np.ndarray:
    beta, gamma = (float(p) for p in params)
    i0 = float(observed["I"][0])
    r0 = float(observed["R"][0])
    config = {
        "N": population, "beta": beta, "gamma": gamma,
        "S0": population - i0 - r0, "I0": i0, "R0": r0,
        "days": len(observed["I"]) - 1, "dt": FIT_DT,
    }
    predicted = SIRModel(config).run_simulation()
    return _scaled_residuals(predicted, observed, ("I", "R"))


def _seir_residuals(params, observed: dict, population: float) -> np.ndarray:
    beta_eff, sigma, gamma = (float(p) for p in params)
    e0 = float(observed["E"][0])
    i0 = float(observed["I"][0])
    r0 = float(observed["R"][0])
    config = {
        "N": population, "beta": beta_eff, "r": 1.0, "sigma": sigma, "gamma": gamma,
        "S0": population - e0 - i0 - r0, "E0": e0, "I0": i0, "R0": r0,
        "days": len(observed["I"]) - 1, "dt": FIT_DT,
    }
    predicted = SEIRModel(config).run_simulation()
    return _scaled_residuals(predicted, observed, ("I", "R"))


def _standard_errors(jacobian: np.ndarray, residuals: np.ndarray) -> np.ndarray:
    """Asymptotic standard errors from the Gauss-Newton covariance estimate."""
    n_params = jacobian.shape[1]
    dof = max(residuals.size - n_params, 1)
    variance = float(residuals @ residuals) / dof
    try:
        covariance = np.linalg.inv(jacobian.T @ jacobian) * variance
        return np.sqrt(np.clip(np.diag(covariance), 0.0, None))
    except np.linalg.LinAlgError:
        return np.full(n_params, np.nan)


def _build_result(model_name, method, names, values, errors, residuals, success, message):
    return EstimationResult(
        model_name=model_name,
        method=method,
        parameters={n: float(v) for n, v in zip(names, values)},
        errors={n: float(e) for n, e in zip(names, errors)},
        normalised_rmse=float(np.sqrt(np.mean(residuals ** 2))),
        sse=float(np.sum(residuals ** 2)),
        success=success,
        message=message,
    )


def _fit(residual_fn, x0, lower, upper, names, model_name) -> list[EstimationResult]:
    """Run both algorithms; failures are logged and the other result is kept."""
    results: list[EstimationResult] = []
    x0 = np.asarray(x0, dtype=float)
    lower = np.asarray(lower, dtype=float)
    upper = np.asarray(upper, dtype=float)

    try:
        fit = least_squares(residual_fn, x0, bounds=(lower, upper), method="trf")
        residuals = np.asarray(fit.fun, dtype=float)
        errors = _standard_errors(fit.jac, residuals)
        results.append(
            _build_result(model_name, "least_squares", names, fit.x, errors,
                          residuals, bool(fit.success), str(fit.message))
        )
    except Exception as exc:  # solver problems must not stop the pipeline
        logger.error("least_squares fit of %s failed: %s", model_name, exc)

    try:
        def objective(p):
            res = residual_fn(p)
            return float(np.dot(res, res))

        simplex = minimize(
            objective, x0, method="Nelder-Mead", bounds=list(zip(lower, upper)),
            options={"maxiter": 4000, "xatol": 1e-8, "fatol": 1e-12},
        )
        residuals = residual_fn(simplex.x)
        results.append(
            _build_result(model_name, "nelder-mead", names, simplex.x,
                          np.full(len(names), np.nan), residuals,
                          bool(simplex.success), str(simplex.message))
        )
    except Exception as exc:
        logger.error("Nelder-Mead fit of %s failed: %s", model_name, exc)

    for result in results:
        logger.info("%s fit (%s): %s", model_name, result.method, result.parameters)
    return results


# ------------------------------------------------------------- public API
def estimate_sir(observed: dict, population: float) -> list[EstimationResult]:
    """Fit beta and gamma of the SIR model.  Returns one result per algorithm."""
    _check_observed(observed)
    pop = float(population)
    results = _fit(
        lambda p: _sir_residuals(p, observed, pop),
        x0=[0.1, 0.1], lower=[1e-6, 1e-4], upper=[2.0, 2.0],
        names=("beta", "gamma"), model_name="SIR",
    )
    for result in results:
        beta, gamma = result.parameters["beta"], result.parameters["gamma"]
        result.derived = {"R0": beta / gamma}
    return results


def estimate_seir(observed: dict, population: float) -> list[EstimationResult]:
    """Fit beta_eff (= beta * r), sigma and gamma of the SEIR model."""
    _check_observed(observed)
    pop = float(population)
    results = _fit(
        lambda p: _seir_residuals(p, observed, pop),
        x0=[0.3, 0.2, 0.1], lower=[1e-6, 1e-3, 1e-4], upper=[5.0, 2.0, 2.0],
        names=("beta_eff", "sigma", "gamma"), model_name="SEIR",
    )
    for result in results:
        result.derived = {"R0": result.parameters["beta_eff"] / result.parameters["gamma"]}
    return results


def best_estimate(estimates: list[EstimationResult]) -> EstimationResult | None:
    """Return the estimate with the smallest normalised RMSE (None if no valid fit)."""
    candidates = [e for e in estimates if np.isfinite(e.normalised_rmse)]
    if not candidates:
        return None
    return min(candidates, key=lambda e: e.normalised_rmse)


def predict_series(model_name: str, parameters: dict, observed: dict, population: float) -> dict:
    """Simulate a fitted model from the observed initial conditions.

    Returns:
        dict of numpy arrays with keys S, E, I, R (SEIR also includes time).
    """
    _check_observed(observed)
    pop = float(population)
    if model_name == "SIR":
        i0, r0 = float(observed["I"][0]), float(observed["R"][0])
        config = {
            "N": pop, "beta": parameters["beta"], "gamma": parameters["gamma"],
            "S0": pop - i0 - r0, "I0": i0, "R0": r0,
            "days": len(observed["I"]) - 1, "dt": FIT_DT,
        }
        return SIRModel(config).run_simulation()
    if model_name == "SEIR":
        e0, i0, r0 = float(observed["E"][0]), float(observed["I"][0]), float(observed["R"][0])
        config = {
            "N": pop, "beta": parameters["beta_eff"], "r": 1.0,
            "sigma": parameters["sigma"], "gamma": parameters["gamma"],
            "S0": pop - e0 - i0 - r0, "E0": e0, "I0": i0, "R0": r0,
            "days": len(observed["I"]) - 1, "dt": FIT_DT,
        }
        return SEIRModel(config).run_simulation()
    raise ValueError(f"unknown model '{model_name}'")


def write_estimation_file(path, estimates: list[EstimationResult]) -> Path:
    """Write fitted values, errors and fit quality to a text file."""
    lines = ["Parameter estimation results", "=" * 28, ""]
    for est in estimates:
        lines.append(f"Model: {est.model_name}    Method: {est.method}")
        lines.append(f"  Converged: {est.success}  ({est.message})")
        lines.append(f"  {'Parameter':<12}{'Fitted value':>16}{'Std. error':>16}")
        for name, value in est.parameters.items():
            error = est.errors.get(name, float('nan'))
            lines.append(f"  {name:<12}{value:>16.6f}{error:>16.6f}")
        for name, value in est.derived.items():
            lines.append(f"  derived {name:<8}{value:>16.6f}")
        lines.append(f"  Normalised RMSE: {est.normalised_rmse:.6f}   SSE: {est.sse:.6f}")
        lines.append("")
    return write_lines(path, lines)
