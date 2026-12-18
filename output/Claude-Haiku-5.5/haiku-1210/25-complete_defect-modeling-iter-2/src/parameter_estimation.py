"""Least-squares parameter estimation for the SIR and SEIR models fitted to case data."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

logger = logging.getLogger(__name__)

PENALTY = 1e6  # residual value returned when an ODE solve fails


@dataclass
class EstimationResult:
    """Outcome of a parameter fit."""

    model: str
    parameters: dict[str, float]
    standard_errors: dict[str, float]
    rmse: float
    converged: bool
    message: str
    fitted_curves: dict[str, np.ndarray] = field(default_factory=dict)


def _sir_rhs(_t, y, beta, gamma, population):
    s, i, r = y
    new_infections = beta * s * i / population
    return [-new_infections, new_infections - gamma * i, gamma * i]


def _seir_rhs(_t, y, beta, sigma, gamma, population):
    s, e, i, r = y
    new_infections = beta * s * i / population
    return [-new_infections, new_infections - sigma * e, sigma * e - gamma * i, gamma * i]


def _solve(rhs, y0, t_eval, args):
    """Integrate an ODE on the observation grid; return None on failure."""
    sol = solve_ivp(rhs, (t_eval[0], t_eval[-1]), y0, t_eval=t_eval, args=args,
                    method="LSODA", rtol=1e-6, atol=1e-3)
    if not sol.success or sol.y.shape[1] != t_eval.size:
        return None
    return sol.y


def _validate_series(observed_i, observed_r, population):
    i_obs = np.asarray(observed_i, dtype=float).ravel()
    r_obs = np.asarray(observed_r, dtype=float).ravel()
    if i_obs.size != r_obs.size:
        raise ValueError("observed series must have the same length")
    if i_obs.size < 5:
        raise ValueError("at least 5 observations are required for estimation")
    if not (np.all(np.isfinite(i_obs)) and np.all(np.isfinite(r_obs))):
        raise ValueError("observed series contain non-finite values")
    if population <= 0:
        raise ValueError("population must be positive")
    return i_obs, r_obs


def _multistart_least_squares(residuals, starts, lower, upper):
    """Run bounded least squares from several starting points; keep the best cost."""
    best = None
    for x0 in starts:
        try:
            res = least_squares(residuals, x0, bounds=(lower, upper), method="trf")
        except (ValueError, FloatingPointError, RuntimeError) as exc:
            logger.warning("least-squares run from %s failed: %s", x0, exc)
            continue
        if best is None or res.cost < best.cost:
            best = res
    if best is None:
        raise RuntimeError("parameter estimation failed for all starting points")
    return best


def _standard_errors(result) -> np.ndarray:
    """Asymptotic standard errors from the Jacobian at the solution."""
    dof = max(result.fun.size - result.x.size, 1)
    s2 = 2.0 * result.cost / dof
    cov = np.linalg.pinv(result.jac.T @ result.jac) * s2
    return np.sqrt(np.clip(np.diag(cov), 0.0, None))


def _rmse(fitted: dict[str, np.ndarray], i_obs, r_obs) -> float:
    errors = np.concatenate([(fitted["I"] - i_obs) ** 2, (fitted["R"] - r_obs) ** 2])
    return float(np.sqrt(np.mean(errors)))


def estimate_sir(observed_i, observed_r, population: float) -> EstimationResult:
    """Fit beta and gamma of the SIR model to observed active cases and removed cases.

    The initial conditions are taken from the first observation: I0 = observed_i[0],
    R0 = observed_r[0].
    """
    i_obs, r_obs = _validate_series(observed_i, observed_r, population)
    t_eval = np.arange(i_obs.size, dtype=float)
    i0 = max(float(i_obs[0]), 1.0)
    r0 = max(float(r_obs[0]), 0.0)
    scale = max(float(np.max(i_obs)), float(np.max(r_obs)), 1.0)

    def simulate(params):
        beta, gamma = params
        return _solve(_sir_rhs, [population - i0 - r0, i0, r0], t_eval,
                      (beta, gamma, population))

    def residuals(params):
        y = simulate(params)
        if y is None:
            return np.full(2 * t_eval.size, PENALTY)
        return np.concatenate([(y[1] - i_obs) / scale, (y[2] - r_obs) / scale])

    result = _multistart_least_squares(
        residuals, [[0.3, 0.1], [0.1, 0.05], [0.6, 0.2]], [1e-6, 1e-6], [5.0, 5.0])
    y = simulate(result.x)
    if y is None:
        raise RuntimeError("SIR solution could not be computed at the fitted parameters")
    errors = _standard_errors(result)
    fitted = {"S": y[0], "I": y[1], "R": y[2]}
    return EstimationResult(
        model="SIR",
        parameters={"beta": float(result.x[0]), "gamma": float(result.x[1])},
        standard_errors={"beta": float(errors[0]), "gamma": float(errors[1])},
        rmse=_rmse(fitted, i_obs, r_obs),
        converged=bool(result.success),
        message=str(result.message),
        fitted_curves=fitted,
    )


def estimate_seir(observed_i, observed_r, population: float) -> EstimationResult:
    """Fit beta, sigma and gamma of the SEIR model to observed active and removed cases.

    The exposed compartment is not observed; the fit starts with E0 = 0.
    """
    i_obs, r_obs = _validate_series(observed_i, observed_r, population)
    t_eval = np.arange(i_obs.size, dtype=float)
    i0 = max(float(i_obs[0]), 1.0)
    r0 = max(float(r_obs[0]), 0.0)
    e0 = 0.0
    scale = max(float(np.max(i_obs)), float(np.max(r_obs)), 1.0)

    def simulate(params):
        beta, sigma, gamma = params
        return _solve(_seir_rhs, [population - e0 - i0 - r0, e0, i0, r0], t_eval,
                      (beta, sigma, gamma, population))

    def residuals(params):
        y = simulate(params)
        if y is None:
            return np.full(2 * t_eval.size, PENALTY)
        return np.concatenate([(y[2] - i_obs) / scale, (y[3] - r_obs) / scale])

    result = _multistart_least_squares(
        residuals,
        [[0.3, 0.1, 0.1], [0.5, 0.2, 0.05], [0.2, 0.3, 0.2]],
        [1e-6, 1e-6, 1e-6], [5.0, 5.0, 5.0])
    y = simulate(result.x)
    if y is None:
        raise RuntimeError("SEIR solution could not be computed at the fitted parameters")
    errors = _standard_errors(result)
    fitted = {"S": y[0], "E": y[1], "I": y[2], "R": y[3]}
    return EstimationResult(
        model="SEIR",
        parameters={"beta": float(result.x[0]), "sigma": float(result.x[1]),
                    "gamma": float(result.x[2])},
        standard_errors={"beta": float(errors[0]), "sigma": float(errors[1]),
                         "gamma": float(errors[2])},
        rmse=_rmse(fitted, i_obs, r_obs),
        converged=bool(result.success),
        message=str(result.message),
        fitted_curves=fitted,
    )
