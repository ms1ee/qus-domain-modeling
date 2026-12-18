"""Parameter estimation for the SIR and SEIR models fitted to observed data."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

from reporting import write_text_report
from validation import check_finite_array, require_non_negative, require_positive

logger = logging.getLogger(__name__)

PENALTY = 1e3


def _sir_rhs(_t, y, beta, gamma, population):
    S, I, R = y
    new = beta * S * I / population
    return [-new, new - gamma * I, gamma * I]


def _seir_rhs(_t, y, beta, sigma, gamma, population):
    S, E, I, R = y
    new = beta * S * I / population
    return [-new, new - sigma * E, sigma * E - gamma * I, gamma * I]


def _solve(rhs, y0, times, args) -> Optional[np.ndarray]:
    """Integrate an ODE and return the state evaluated at ``times`` or None on failure."""
    try:
        sol = solve_ivp(
            rhs,
            (times[0], times[-1]),
            y0,
            t_eval=times,
            args=args,
            method="LSODA",
            rtol=1e-6,
            atol=1e-8,
        )
    except (ValueError, FloatingPointError) as exc:
        logger.debug("ODE solve failed: %s", exc)
        return None
    if not sol.success or sol.y.shape[1] != len(times):
        return None
    return sol.y


def simulate_sir(beta, gamma, population, I0, R0, times) -> Optional[Dict[str, np.ndarray]]:
    """Simulate the SIR model on the given time points."""
    times = np.asarray(times, dtype=float)
    y0 = [population - I0 - R0, I0, R0]
    y = _solve(_sir_rhs, y0, times, (beta, gamma, population))
    if y is None:
        return None
    return {"S": y[0], "I": y[1], "R": y[2]}


def simulate_seir(beta, sigma, gamma, population, E0, I0, R0, times) -> Optional[Dict[str, np.ndarray]]:
    """Simulate the SEIR model on the given time points."""
    times = np.asarray(times, dtype=float)
    y0 = [population - E0 - I0 - R0, E0, I0, R0]
    y = _solve(_seir_rhs, y0, times, (beta, sigma, gamma, population))
    if y is None:
        return None
    return {"S": y[0], "E": y[1], "I": y[2], "R": y[3]}


def _make_residual(simulate: Callable, I_obs: np.ndarray, R_obs: np.ndarray) -> Callable:
    """Build a scaled residual vector comparing simulated and observed I and R."""
    scale_I = max(float(np.max(np.abs(I_obs))), 1.0)
    scale_R = max(float(np.max(np.abs(R_obs))), 1.0)
    n = I_obs.size

    def residual(theta):
        sim = simulate(theta)
        if sim is None:
            return np.full(2 * n, PENALTY)
        res = np.concatenate(((sim["I"] - I_obs) / scale_I, (sim["R"] - R_obs) / scale_R))
        return np.nan_to_num(res, nan=PENALTY, posinf=PENALTY, neginf=-PENALTY)

    return residual


def _multistart(residual, starts, lower, upper):
    """Run least squares from several starting points and keep the best fit."""
    best = None
    for x0 in starts:
        try:
            res = least_squares(
                residual,
                np.asarray(x0, dtype=float),
                bounds=(lower, upper),
                method="trf",
                x_scale="jac",
                max_nfev=200,
            )
        except (ValueError, FloatingPointError) as exc:
            logger.warning("Optimisation from %s failed: %s", x0, exc)
            continue
        if best is None or res.cost < best.cost:
            best = res
    if best is None:
        raise RuntimeError("parameter estimation failed for all starting points")
    return best


def _summarise(model_name, names, result, simulate, I_obs, R_obs) -> dict:
    """Build the result dictionary including standard errors and fit errors."""
    theta = np.asarray(result.x, dtype=float)
    resid = np.asarray(result.fun, dtype=float)
    n_resid = resid.size
    dof = max(n_resid - theta.size, 1)
    s2 = float(np.sum(resid ** 2) / dof)
    try:
        cov = np.linalg.pinv(result.jac.T @ result.jac) * s2
        se = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except (np.linalg.LinAlgError, ValueError, AttributeError):
        se = np.full(theta.size, np.nan)
    sim = simulate(theta)
    if sim is None:
        raise RuntimeError(f"{model_name} simulation failed at the fitted parameters")
    rmse_I = float(np.sqrt(np.mean((sim["I"] - I_obs) ** 2)))
    rmse_R = float(np.sqrt(np.mean((sim["R"] - R_obs) ** 2)))
    summary = {
        "model": model_name,
        "parameters": {name: float(v) for name, v in zip(names, theta)},
        "std_errors": {name: float(e) for name, e in zip(names, se)},
        "success": bool(result.success),
        "cost": float(result.cost),
        "rmse_I": rmse_I,
        "rmse_R": rmse_R,
        "n_obs": int(I_obs.size),
        "fitted": {"I": sim["I"], "R": sim["R"]},
    }
    if "beta" in summary["parameters"] and summary["parameters"].get("gamma", 0) > 0:
        summary["R0"] = summary["parameters"]["beta"] / summary["parameters"]["gamma"]
    return summary


def _prepare_observations(I_obs, R_obs, times):
    I_arr = check_finite_array("I_obs", I_obs)
    R_arr = check_finite_array("R_obs", R_obs)
    if I_arr.ndim != 1 or I_arr.shape != R_arr.shape or I_arr.size < 3:
        raise ValueError("I_obs and R_obs must be 1-D arrays of equal length >= 3")
    if times is None:
        time_arr = np.arange(I_arr.size, dtype=float)
    else:
        time_arr = check_finite_array("times", times)
        if time_arr.shape != I_arr.shape or np.any(np.diff(time_arr) <= 0):
            raise ValueError("times must be strictly increasing and match the data length")
    return I_arr, R_arr, time_arr


def fit_sir(I_obs, R_obs, population, times=None) -> dict:
    """Estimate beta and gamma of the SIR model from observed I and R series."""
    N = require_positive("population", population)
    I_arr, R_arr, time_arr = _prepare_observations(I_obs, R_obs, times)
    I0 = max(float(I_arr[0]), 1.0)
    R0 = max(float(R_arr[0]), 0.0)

    def simulate(theta):
        return simulate_sir(theta[0], theta[1], N, I0, R0, time_arr)

    residual = _make_residual(simulate, I_arr, R_arr)
    starts = [[0.5, 0.1], [1.0, 0.2], [2.0, 0.5], [0.2, 0.05]]
    result = _multistart(residual, starts, np.array([0.0, 1e-6]), np.array([10.0, 10.0]))
    return _summarise("SIR", ("beta", "gamma"), result, simulate, I_arr, R_arr)


def fit_seir(I_obs, R_obs, population, E0, times=None) -> dict:
    """Estimate beta, sigma and gamma of the SEIR model; E0 is the initial exposed count."""
    N = require_positive("population", population)
    E_init = require_non_negative("E0", E0)
    I_arr, R_arr, time_arr = _prepare_observations(I_obs, R_obs, times)
    I0 = max(float(I_arr[0]), 1.0)
    R0 = max(float(R_arr[0]), 0.0)

    def simulate(theta):
        return simulate_seir(theta[0], theta[1], theta[2], N, E_init, I0, R0, time_arr)

    residual = _make_residual(simulate, I_arr, R_arr)
    starts = [[0.5, 0.2, 0.1], [1.0, 0.3, 0.2], [0.3, 0.1, 0.05], [2.0, 0.5, 0.3]]
    result = _multistart(
        residual,
        starts,
        np.array([0.0, 1e-6, 1e-6]),
        np.array([10.0, 10.0, 10.0]),
    )
    return _summarise("SEIR", ("beta", "sigma", "gamma"), result, simulate, I_arr, R_arr)


def write_estimation_report(results: Sequence[dict], path) -> Path:
    """Write fitted parameters, standard errors and fit errors to a text file."""
    lines = ["Parameter estimation results", "=" * 40, ""]
    for res in results:
        lines.append(f"Model: {res['model']}")
        for name, value in res["parameters"].items():
            se = res["std_errors"].get(name, float("nan"))
            lines.append(f"  {name} = {value:.6g} +/- {se:.6g}")
        if "R0" in res:
            lines.append(f"  R0 = beta/gamma = {res['R0']:.6g}")
        lines.append(f"  RMSE (I) = {res['rmse_I']:.6g}")
        lines.append(f"  RMSE (R) = {res['rmse_R']:.6g}")
        lines.append(f"  observations = {res['n_obs']}, converged = {res['success']}")
        lines.append("")
    return write_text_report(path, lines)
