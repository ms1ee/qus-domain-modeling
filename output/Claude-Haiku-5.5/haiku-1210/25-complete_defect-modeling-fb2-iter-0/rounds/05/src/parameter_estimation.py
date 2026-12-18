"""Parameter estimation for the SI, SIR and SEIR models.

Models are fitted to observed daily infectious (I) and recovered (R) counts
by minimising simulated-versus-observed residuals with either a
least-squares trust-region method or Nelder-Mead. Standard errors come from
the Gauss-Newton approximation of the covariance matrix, using a numerical
Jacobian of the residuals.
"""

import logging
import os
from dataclasses import dataclass

import numpy as np
from scipy.optimize import least_squares, minimize

from models._ode import integrate_daily
from validation import check_positive

logger = logging.getLogger(__name__)

SUPPORTED_METHODS = ("least_squares", "nelder-mead")
PENALTY = 1.0e6
SI_BOUNDS = [(1e-4, 5.0)]
SIR_BOUNDS = [(1e-4, 5.0), (1e-4, 5.0)]
SEIR_BOUNDS = [(1e-4, 5.0), (1e-3, 5.0), (1e-4, 5.0)]


@dataclass
class ParameterEstimation:
    """A fitted parameter with its estimation method and standard error."""

    name: str
    method: str
    fitted_value: float
    estimation_error: float


def simulate_si(k, population, i0, days, dt):
    """Simulate the SI model with transmission coefficient ``k = beta * r``.

    Returns:
        numpy.ndarray: Shape (days+1, 2) with columns S and I.
    """
    s0 = population - i0
    if s0 < 0:
        raise ValueError("I0 exceeds the population")

    def rhs(y, t):
        susceptible, infectious = y
        new = k * susceptible * infectious / population
        return [-new, new]

    return integrate_daily(rhs, [s0, i0], days, dt)


def simulate_sir(beta, gamma, population, i0, r0, days, dt):
    """Simulate the SIR model.

    Returns:
        numpy.ndarray: Shape (days+1, 3) with columns S, I and R.
    """
    s0 = population - i0 - r0
    if s0 < 0:
        raise ValueError("initial compartments exceed the population")

    def rhs(y, t):
        susceptible, infectious, _ = y
        new = beta * susceptible * infectious / population
        recoveries = gamma * infectious
        return [-new, new - recoveries, recoveries]

    return integrate_daily(rhs, [s0, i0, r0], days, dt)


def simulate_seir(beta, sigma, gamma, population, e0, i0, r0, days, dt):
    """Simulate the SEIR model.

    Returns:
        numpy.ndarray: Shape (days+1, 4) with columns S, E, I and R.
    """
    s0 = population - e0 - i0 - r0
    if s0 < 0:
        raise ValueError("initial compartments exceed the population")

    def rhs(y, t):
        susceptible, exposed, infectious, _ = y
        new = beta * susceptible * infectious / population
        progression = sigma * exposed
        recoveries = gamma * infectious
        return [-new, new - progression, progression - recoveries, recoveries]

    return integrate_daily(rhs, [s0, e0, i0, r0], days, dt)


def _as_observation(series, name):
    """Convert an observed series to a 1-D float array with at least two points."""
    arr = np.asarray(series, dtype=float)
    if arr.ndim != 1 or arr.size < 2:
        raise ValueError(f"{name} must be a 1-D series with at least two points")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contains non-finite values")
    return arr


def _residuals(simulate, theta, observed):
    """Stack residuals of the selected simulated columns against observations."""
    total = sum(len(obs) for _, obs in observed)
    try:
        trajectory = simulate(theta)
    except (RuntimeError, ValueError, OverflowError, FloatingPointError):
        return np.full(total, PENALTY)
    residual = np.concatenate([trajectory[:, col] - obs for col, obs in observed])
    return np.nan_to_num(residual, nan=PENALTY, posinf=PENALTY, neginf=-PENALTY)


def _numerical_jacobian(func, theta):
    """Central-difference Jacobian of ``func`` at ``theta``."""
    base = func(theta)
    jac = np.empty((base.size, theta.size))
    for i in range(theta.size):
        step = np.zeros_like(theta)
        h = 1e-6 * max(abs(theta[i]), 1e-4)
        step[i] = h
        jac[:, i] = (func(theta + step) - func(theta - step)) / (2.0 * h)
    return np.nan_to_num(jac)


def _standard_errors(jac, residual, n_params):
    """Standard errors from the Gauss-Newton covariance approximation."""
    dof = max(len(residual) - n_params, 1)
    sigma2 = float(np.sum(residual ** 2)) / dof
    try:
        covariance = sigma2 * np.linalg.pinv(jac.T @ jac)
        errors = np.sqrt(np.maximum(np.diag(covariance), 0.0))
    except np.linalg.LinAlgError:
        errors = np.full(n_params, np.nan)
    return errors


def _fit(simulate, names, theta0, bounds, observed, method):
    """Fit parameters and return a list of ``ParameterEstimation`` objects.

    Raises:
        ValueError: If the method is unsupported.
    """
    if method not in SUPPORTED_METHODS:
        raise ValueError(f"unsupported estimation method {method!r}")
    theta0 = np.asarray(theta0, dtype=float)
    lower = np.array([b[0] for b in bounds], dtype=float)
    upper = np.array([b[1] for b in bounds], dtype=float)

    def residual(theta):
        return _residuals(simulate, theta, observed)

    if method == "least_squares":
        solution = least_squares(residual, theta0, bounds=(lower, upper), x_scale="jac")
        theta = solution.x
    else:
        def sse(theta):
            r = residual(theta)
            return float(np.dot(r, r))

        solution = minimize(sse, theta0, method="Nelder-Mead", bounds=list(bounds),
                            options={"maxiter": 5000, "xatol": 1e-9, "fatol": 1e-6})
        theta = np.clip(solution.x, lower, upper)

    final_residual = residual(theta)
    jac = _numerical_jacobian(residual, theta)
    errors = _standard_errors(jac, final_residual, len(names))
    logger.info("%s fit (%s): %s", names, method, np.array2string(theta, precision=6))
    return [ParameterEstimation(name, method, float(value), float(error))
            for name, value, error in zip(names, theta, errors)]


def fit_si(infectious, population, dt=0.1, method="least_squares"):
    """Estimate the SI transmission coefficient k = beta * r.

    Args:
        infectious: Observed daily infectious counts (day 0 first).
        population: Total population N.
        dt: Integration step in days.
        method: "least_squares" or "nelder-mead".

    Returns:
        list[ParameterEstimation]: The fitted parameter "k".
    """
    i_obs = _as_observation(infectious, "infectious")
    population = check_positive("population", population)
    days = len(i_obs) - 1
    i0 = float(i_obs[0])

    def simulate(theta):
        return simulate_si(theta[0], population, i0, days, dt)

    return _fit(simulate, ["k"], [0.3], SI_BOUNDS, [(1, i_obs)], method)


def fit_sir(infectious, recovered, population, dt=0.1, method="least_squares"):
    """Estimate beta and gamma of the SIR model.

    Args:
        infectious: Observed daily infectious counts.
        recovered: Observed daily recovered counts (same length).
        population: Total population N.
        dt: Integration step in days.
        method: "least_squares" or "nelder-mead".

    Returns:
        list[ParameterEstimation]: Fitted "beta" and "gamma".
    """
    i_obs = _as_observation(infectious, "infectious")
    r_obs = _as_observation(recovered, "recovered")
    if len(i_obs) != len(r_obs):
        raise ValueError("infectious and recovered series must have equal length")
    population = check_positive("population", population)
    days = len(i_obs) - 1
    i0 = float(i_obs[0])
    r0 = float(r_obs[0])

    def simulate(theta):
        return simulate_sir(theta[0], theta[1], population, i0, r0, days, dt)

    return _fit(simulate, ["beta", "gamma"], [0.2, 0.1], SIR_BOUNDS,
                [(1, i_obs), (2, r_obs)], method)


def fit_seir(infectious, recovered, population, e0, dt=0.1, method="least_squares"):
    """Estimate beta, sigma and gamma of the SEIR model.

    Args:
        infectious: Observed daily infectious counts.
        recovered: Observed daily recovered counts.
        population: Total population N.
        e0: Initial exposed count (not observed directly).
        dt: Integration step in days.
        method: "least_squares" or "nelder-mead".

    Returns:
        list[ParameterEstimation]: Fitted "beta", "sigma" and "gamma".
    """
    i_obs = _as_observation(infectious, "infectious")
    r_obs = _as_observation(recovered, "recovered")
    if len(i_obs) != len(r_obs):
        raise ValueError("infectious and recovered series must have equal length")
    population = check_positive("population", population)
    days = len(i_obs) - 1
    i0 = float(i_obs[0])
    r0 = float(r_obs[0])
    e0 = float(e0)

    def simulate(theta):
        return simulate_seir(theta[0], theta[1], theta[2], population,
                             e0, i0, r0, days, dt)

    return _fit(simulate, ["beta", "sigma", "gamma"], [0.3, 0.2, 0.1], SEIR_BOUNDS,
                [(2, i_obs), (3, r_obs)], method)


def estimates_to_values(estimates):
    """Convert a list of ``ParameterEstimation`` objects to ``{name: value}``."""
    return {item.name: item.fitted_value for item in estimates}


def write_parameter_estimation(path, estimates, metadata_lines):
    """Write the parameter estimation report.

    Args:
        path: Output text file path.
        estimates: Mapping model name -> method name -> list of estimates.
        metadata_lines: Extra header lines (data source, population, ...).

    Raises:
        OSError: If the file cannot be written.
    """
    lines = ["Parameter estimation results", "=" * 60]
    lines.extend(metadata_lines)
    for model, by_method in estimates.items():
        for method, items in by_method.items():
            lines.append("")
            lines.append(f"{model} model (method: {method})")
            lines.append(f"{'parameter':<12}{'fitted value':>20}{'std. error':>20}")
            for item in items:
                lines.append(f"{item.name:<12}{item.fitted_value:>20.6g}"
                             f"{item.estimation_error:>20.6g}")
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
