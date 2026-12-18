"""Parameter estimation for SIR and SEIR models fitted to observed series (PRD 2.2)."""

import logging
import math

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares, minimize

from validation import require_range

LOGGER = logging.getLogger(__name__)
PENALTY = 1e6
ALGORITHMS = ("least_squares", "nelder_mead")


class ParameterEstimate:
    """A fitted parameter with its standard error and the algorithm used."""

    def __init__(self, parameter_name, fitted_value, error, algorithm):
        self.parameter_name = parameter_name
        self.fitted_value = float(fitted_value)
        self.error = float(error)
        self.algorithm = algorithm

    def __repr__(self):
        return (f"ParameterEstimate({self.parameter_name}={self.fitted_value:.6g} "
                f"+/- {self.error:.3g})")


def simulate_sir_series(beta, gamma, population, I0, R0, n_points):
    """Solve the SIR system and sample it at days 0..n_points-1.

    Returns:
        dict with arrays "S", "I", "R", or None if the solver fails.
    """
    if n_points < 2:
        raise ValueError("n_points must be at least 2")
    s0 = population - I0 - R0

    def rhs(_, y):
        s_val, i_val, _r = y
        new = beta * s_val * i_val / population
        return [-new, new - gamma * i_val, gamma * i_val]

    sol = solve_ivp(rhs, (0.0, float(n_points - 1)), [s0, I0, R0],
                    t_eval=np.arange(n_points, dtype=float), rtol=1e-6, atol=1e-6)
    if not sol.success or sol.y.shape[1] != n_points:
        return None
    return {"S": sol.y[0], "I": sol.y[1], "R": sol.y[2]}


def simulate_seir_series(beta, sigma, gamma, population, E0, I0, R0, n_points):
    """Solve the SEIR system and sample it at days 0..n_points-1.

    Returns:
        dict with arrays "S", "E", "I", "R", or None if the solver fails.
    """
    if n_points < 2:
        raise ValueError("n_points must be at least 2")
    s0 = population - E0 - I0 - R0

    def rhs(_, y):
        s_val, e_val, i_val, _r = y
        force = beta * s_val * i_val / population
        return [-force, force - sigma * e_val, sigma * e_val - gamma * i_val, gamma * i_val]

    sol = solve_ivp(rhs, (0.0, float(n_points - 1)), [s0, E0, I0, R0],
                    t_eval=np.arange(n_points, dtype=float), rtol=1e-6, atol=1e-6)
    if not sol.success or sol.y.shape[1] != n_points:
        return None
    return {"S": sol.y[0], "E": sol.y[1], "I": sol.y[2], "R": sol.y[3]}


def _as_series(values, name):
    arr = np.asarray(values, dtype=float).ravel()
    if arr.size < 3:
        raise ValueError(f"{name} needs at least 3 observations")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contains non-finite values")
    return arr


def _make_residual(simulate, observed_i, observed_r, lower, upper):
    """Build a residual function (model minus data for I and R) with bound clipping."""
    def residual(params):
        p = np.clip(params, lower, upper)
        sim = simulate(p)
        if sim is None or not np.all(np.isfinite(sim["I"])):
            return np.full(2 * len(observed_i), PENALTY)
        return np.concatenate([sim["I"] - observed_i, sim["R"] - observed_r])
    return residual


def _fit(residual, starts, lower, upper, method):
    """Minimise the sum of squared residuals from several starts; return the best fit."""
    if method not in ALGORITHMS:
        raise ValueError(f"unknown estimation method {method!r}; use one of {ALGORITHMS}")
    best = None
    for start in starts:
        start = np.clip(np.asarray(start, dtype=float), lower, upper)
        try:
            if method == "least_squares":
                res = least_squares(residual, start, bounds=(lower, upper))
                params = res.x
            else:
                res = minimize(lambda p: float(np.sum(residual(p) ** 2)), start,
                               method="Nelder-Mead",
                               options={"maxiter": 4000, "xatol": 1e-8, "fatol": 1e-8})
                params = np.clip(res.x, lower, upper)
            cost = float(np.sum(residual(params) ** 2))
        except (ValueError, FloatingPointError, np.linalg.LinAlgError) as exc:
            LOGGER.warning("Fit from start %s failed: %s", start, exc)
            continue
        if np.isfinite(cost) and (best is None or cost < best[1]):
            best = (params, cost)
    if best is None:
        raise RuntimeError("parameter fitting failed for all starting points")
    return best


def _standard_errors(residual, params):
    """Approximate standard errors from a finite-difference Jacobian."""
    params = np.asarray(params, dtype=float)
    r0 = residual(params)
    m, n = r0.size, params.size
    jac = np.empty((m, n))
    for j in range(n):
        h = 1e-6 * max(abs(params[j]), 1e-3)
        shifted = params.copy()
        shifted[j] += h
        jac[:, j] = (residual(shifted) - r0) / h
    dof = m - n
    if dof <= 0:
        return np.full(n, np.nan)
    s2 = float(np.sum(r0 ** 2)) / dof
    cov = s2 * np.linalg.pinv(jac.T @ jac)
    return np.sqrt(np.clip(np.diag(cov), 0.0, None))


def fit_sir(observed_i, observed_r, population, method="least_squares"):
    """Fit beta and gamma of the SIR model to observed infectious and recovered counts.

    Returns:
        dict with keys: model, method, estimates (list of ParameterEstimate), params,
        rmse_I, n_obs, basic_reproduction_number.
    """
    obs_i = _as_series(observed_i, "observed_i")
    obs_r = _as_series(observed_r, "observed_r")
    if obs_i.size != obs_r.size:
        raise ValueError("observed series must have equal length")
    pop = require_range("population", population, low=1)
    n = obs_i.size
    i0 = max(float(obs_i[0]), 1.0)
    r0 = max(float(obs_r[0]), 0.0)

    def simulate(p):
        return simulate_sir_series(p[0], p[1], pop, i0, r0, n)

    lower = np.array([0.0, 1e-4])
    upper = np.array([5.0, 5.0])
    starts = [np.array([0.1, 0.05]), np.array([0.3, 0.1]), np.array([0.6, 0.2])]
    residual = _make_residual(simulate, obs_i, obs_r, lower, upper)
    params, _ = _fit(residual, starts, lower, upper, method)
    errors = _standard_errors(residual, params)
    names = ("beta", "gamma")
    estimates = [ParameterEstimate(names[k], params[k], errors[k], method)
                 for k in range(2)]
    sim = simulate(params)
    rmse_i = float(math.sqrt(np.mean((sim["I"] - obs_i) ** 2))) if sim else math.nan
    beta, gamma = float(params[0]), float(params[1])
    return {
        "model": "SIR",
        "method": method,
        "estimates": estimates,
        "params": {"beta": beta, "gamma": gamma},
        "rmse_I": rmse_i,
        "n_obs": n,
        "basic_reproduction_number": beta / gamma if gamma > 0 else math.inf,
    }


def fit_seir(observed_i, observed_r, population, method="least_squares"):
    """Fit beta, sigma and gamma of the SEIR model to observed I and R (E0 = 0).

    Returns:
        dict with the same structure as fit_sir.
    """
    obs_i = _as_series(observed_i, "observed_i")
    obs_r = _as_series(observed_r, "observed_r")
    if obs_i.size != obs_r.size:
        raise ValueError("observed series must have equal length")
    pop = require_range("population", population, low=1)
    n = obs_i.size
    i0 = max(float(obs_i[0]), 1.0)
    r0 = max(float(obs_r[0]), 0.0)

    def simulate(p):
        return simulate_seir_series(p[0], p[1], p[2], pop, 0.0, i0, r0, n)

    lower = np.array([0.0, 1e-3, 1e-4])
    upper = np.array([5.0, 5.0, 5.0])
    starts = [np.array([0.3, 0.2, 0.1]), np.array([0.5, 0.3, 0.2]),
              np.array([0.1, 0.1, 0.05])]
    residual = _make_residual(simulate, obs_i, obs_r, lower, upper)
    params, _ = _fit(residual, starts, lower, upper, method)
    errors = _standard_errors(residual, params)
    names = ("beta", "sigma", "gamma")
    estimates = [ParameterEstimate(names[k], params[k], errors[k], method)
                 for k in range(3)]
    sim = simulate(params)
    rmse_i = float(math.sqrt(np.mean((sim["I"] - obs_i) ** 2))) if sim else math.nan
    beta, sigma, gamma = (float(v) for v in params)
    return {
        "model": "SEIR",
        "method": method,
        "estimates": estimates,
        "params": {"beta": beta, "sigma": sigma, "gamma": gamma},
        "rmse_I": rmse_i,
        "n_obs": n,
        "basic_reproduction_number": beta / gamma if gamma > 0 else math.inf,
    }


def write_parameter_estimation(path, fits, notes=None):
    """Write fitted parameters, standard errors and fit statistics to a text file."""
    import os
    from datetime import datetime

    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    lines = ["Parameter estimation results",
             f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}", ""]
    for note in notes or []:
        lines.append(f"Note: {note}")
    for fit in fits:
        lines.append("")
        lines.append(f"Model: {fit['model']}  method: {fit['method']}  "
                     f"observations: {fit['n_obs']}  RMSE(I): {fit['rmse_I']:.4f}")
        lines.append(f"Basic reproduction number (fitted): "
                     f"{fit['basic_reproduction_number']:.4f}")
        lines.append(f"{'parameter':<12}{'fitted_value':>16}{'std_error':>16}")
        for est in fit["estimates"]:
            lines.append(f"{est.parameter_name:<12}{est.fitted_value:>16.6g}"
                         f"{est.error:>16.6g}")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path
