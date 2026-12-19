"""Parameter estimation for the SIR and SEIR models using observed data.

Two algorithms are supported:
  * ``least_squares``: bounded Trust Region Reflective least squares.
  * ``nelder_mead``: bounded Nelder-Mead minimisation of the sum of squares.
Standard errors are obtained from the finite-difference Jacobian at the
optimum, using the residual variance as the scale factor.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import least_squares, minimize

from models.numerics import require_positive
from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from reporting import write_lines

LOGGER = logging.getLogger(__name__)
SUPPORTED_ALGORITHMS = ("least_squares", "nelder_mead")


@dataclass
class ParameterEstimate:
    """A single fitted parameter with its standard error."""
    parameter_name: str
    estimated_value: float
    error: float


@dataclass
class FitResult:
    """Outcome of fitting one model to observed data."""
    model_name: str
    algorithm: str
    estimates: list = field(default_factory=list)
    predicted: dict = field(default_factory=dict)
    rmse: float = float("nan")
    converged: bool = False

    def value(self, parameter_name: str) -> float:
        """Return the estimated value of a named parameter."""
        for estimate in self.estimates:
            if estimate.parameter_name == parameter_name:
                return estimate.estimated_value
        raise KeyError(parameter_name)


def _as_observed(observed, required) -> dict:
    """Validate observed arrays: present, finite, 1-D, equal length."""
    arrays = {}
    for key in required:
        if key not in observed:
            raise ValueError(f"observed data is missing '{key}'")
        arr = np.asarray(observed[key], dtype=float)
        if arr.ndim != 1 or arr.size < 3:
            raise ValueError(f"observed '{key}' must be a 1-D series with at least 3 points")
        if not np.all(np.isfinite(arr)):
            raise ValueError(f"observed '{key}' contains non-finite values")
        arrays[key] = arr
    if len({arr.size for arr in arrays.values()}) != 1:
        raise ValueError("observed series must have the same length")
    return arrays


def _rmse(predicted: dict, observed: dict, keys) -> float:
    """Root-mean-square error over the fitted keys (initial day excluded)."""
    diffs = [(np.asarray(predicted[k], float)[1:] - observed[k][1:]) ** 2 for k in keys]
    return float(math.sqrt(np.mean(np.concatenate(diffs))))


def _standard_errors(residuals, theta) -> np.ndarray:
    """Standard errors from the finite-difference Jacobian at ``theta``."""
    theta = np.asarray(theta, dtype=float)
    r0 = residuals(theta)
    n_obs, n_par = r0.size, theta.size
    jacobian = np.empty((n_obs, n_par))
    for j in range(n_par):
        step = 1e-6 * max(abs(theta[j]), 1e-3)
        delta = np.zeros(n_par)
        delta[j] = step
        jacobian[:, j] = (residuals(theta + delta) - residuals(theta - delta)) / (2.0 * step)
    dof = max(n_obs - n_par, 1)
    scale = float(r0 @ r0) / dof
    normal = jacobian.T @ jacobian
    try:
        covariance = scale * np.linalg.inv(normal)
    except np.linalg.LinAlgError:
        covariance = scale * np.linalg.pinv(normal)
    errors = np.sqrt(np.clip(np.diag(covariance), 0.0, None))
    return np.nan_to_num(errors, nan=float("nan"))


class ParameterEstimator:
    """Fit SIR or SEIR parameters to observed daily compartment data."""

    def __init__(self, algorithm: str = "least_squares", convergence_tolerance: float = 1e-8):
        if algorithm not in SUPPORTED_ALGORITHMS:
            raise ValueError(f"unsupported algorithm '{algorithm}'; choose from {SUPPORTED_ALGORITHMS}")
        self.algorithm = algorithm
        self.convergence_tolerance = require_positive("convergence_tolerance", convergence_tolerance)

    def _optimize(self, residuals, x0, lower, upper):
        """Run the selected optimiser; return (parameters, converged flag)."""
        tol = self.convergence_tolerance
        if self.algorithm == "least_squares":
            result = least_squares(residuals, x0, bounds=(lower, upper),
                                   xtol=tol, ftol=tol, gtol=tol, max_nfev=2000)
            return result.x, bool(result.success)
        result = minimize(lambda t: float(np.sum(residuals(t) ** 2)), x0,
                          method="Nelder-Mead", bounds=list(zip(lower, upper)),
                          options={"xatol": tol, "fatol": tol, "maxiter": 5000})
        return result.x, bool(result.success)

    def fit_sir(self, population, observed) -> FitResult:
        """Estimate beta and gamma of the SIR model from I and R data."""
        population = require_positive("population", population)
        obs = _as_observed(observed, ("I", "R"))
        n_points = obs["I"].size
        i0 = max(float(obs["I"][0]), 1.0)
        r0 = min(max(float(obs["R"][0]), 0.0), population - i0)
        s0 = population - i0 - r0
        scale_i = max(float(np.max(obs["I"])), 1.0)
        scale_r = max(float(np.max(obs["R"])), 1.0)

        def simulate(theta):
            beta, gamma = theta
            model = SIRModel({"N": population, "beta": beta, "gamma": gamma,
                              "S0": s0, "I0": i0, "R0": r0,
                              "days": n_points - 1, "dt": 1.0})
            return model.run_simulation()

        def residuals(theta):
            out = simulate(theta)
            res = np.concatenate([(out["I"][1:] - obs["I"][1:]) / scale_i,
                                  (out["R"][1:] - obs["R"][1:]) / scale_r])
            return np.nan_to_num(res, nan=1e3, posinf=1e3, neginf=-1e3)

        theta, converged = self._optimize(residuals, [0.3, 0.1],
                                          [1e-6, 1e-6], [5.0, 5.0])
        errors = _standard_errors(residuals, theta)
        predicted = simulate(theta)
        estimates = [ParameterEstimate(name, float(value), float(err))
                     for name, value, err in zip(("beta", "gamma"), theta, errors)]
        LOGGER.info("SIR fit (%s): beta=%.6g gamma=%.6g", self.algorithm, theta[0], theta[1])
        return FitResult("SIR", self.algorithm, estimates,
                         {k: predicted[k] for k in ("S", "I", "R")},
                         _rmse(predicted, obs, ("I", "R")), converged)

    def fit_seir(self, population, observed) -> FitResult:
        """Estimate beta, sigma, and gamma of the SEIR model from I and R data.

        The exposed compartment is not directly observed, so its initial value
        is taken from the processed E series (when available) and only I and R
        enter the objective.
        """
        population = require_positive("population", population)
        obs = _as_observed(observed, ("I", "R"))
        n_points = obs["I"].size
        i0 = max(float(obs["I"][0]), 1.0)
        r0 = min(max(float(obs["R"][0]), 0.0), population - i0)
        e0 = 0.0
        if "E" in observed:
            e_arr = np.asarray(observed["E"], dtype=float)
            if e_arr.size and np.isfinite(e_arr[0]):
                e0 = max(float(e_arr[0]), 0.0)
        e0 = min(e0, population - i0 - r0)
        s0 = population - e0 - i0 - r0
        scale_i = max(float(np.max(obs["I"])), 1.0)
        scale_r = max(float(np.max(obs["R"])), 1.0)

        def simulate(theta):
            beta, sigma, gamma = theta
            model = SEIRModel({"N": population, "beta": beta, "sigma": sigma,
                               "gamma": gamma, "S0": s0, "E0": e0, "I0": i0,
                               "R0": r0, "days": n_points - 1, "dt": 1.0})
            return model.run_simulation()

        def residuals(theta):
            out = simulate(theta)
            res = np.concatenate([(out["I"][1:] - obs["I"][1:]) / scale_i,
                                  (out["R"][1:] - obs["R"][1:]) / scale_r])
            return np.nan_to_num(res, nan=1e3, posinf=1e3, neginf=-1e3)

        theta, converged = self._optimize(residuals, [0.3, 0.2, 0.1],
                                          [1e-6, 1e-6, 1e-6], [5.0, 5.0, 5.0])
        errors = _standard_errors(residuals, theta)
        predicted = simulate(theta)
        estimates = [ParameterEstimate(name, float(value), float(err))
                     for name, value, err in zip(("beta", "sigma", "gamma"), theta, errors)]
        LOGGER.info("SEIR fit (%s): beta=%.6g sigma=%.6g gamma=%.6g",
                    self.algorithm, theta[0], theta[1], theta[2])
        return FitResult("SEIR", self.algorithm, estimates,
                         {k: predicted[k] for k in ("S", "E", "I", "R")},
                         _rmse(predicted, obs, ("I", "R")), converged)


def write_parameter_estimation(path, fits, metadata=None):
    """Write fitted values and standard errors to a text file."""
    lines = ["Parameter estimation results", "=" * 40]
    for key, value in (metadata or {}).items():
        lines.append(f"{key}: {value}")
    for fit in fits:
        lines.extend([
            "",
            f"Model: {fit.model_name}",
            f"Algorithm: {fit.algorithm}",
            f"Converged: {'yes' if fit.converged else 'no'}",
            f"RMSE (I and R, days 1..n): {fit.rmse:.6g}",
        ])
        for estimate in fit.estimates:
            lines.append(f"{estimate.parameter_name} = {estimate.estimated_value:.6g} "
                         f"(standard error {estimate.error:.3g})")
    return write_lines(path, lines)
