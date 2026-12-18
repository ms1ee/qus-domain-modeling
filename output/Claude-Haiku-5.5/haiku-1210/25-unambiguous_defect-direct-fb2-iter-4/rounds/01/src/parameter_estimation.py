"""Least-squares parameter estimation for the SIR and SEIR models."""

import logging
import math

import numpy as np
from scipy.optimize import least_squares

from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from config import ensure_parent_dir

logger = logging.getLogger(__name__)


def _prepare(*series):
    """Validate observed series (1-D, finite, equal length, at least 3 points)."""
    arrays = []
    for s in series:
        arr = np.asarray(s, dtype=float)
        if arr.ndim != 1 or arr.size < 3 or not np.all(np.isfinite(arr)):
            raise ValueError("observed series must be 1-D, finite, with >= 3 points")
        arrays.append(arr)
    if len({a.size for a in arrays}) != 1:
        raise ValueError("observed series must all have the same length")
    return arrays


def _weight(*arrays):
    """Scale factor that keeps residuals of order one."""
    scale = max(float(np.max(np.abs(a))) for a in arrays)
    return 1.0 / max(scale, 1.0)


def _standard_errors(jac, residuals, n_params):
    """Asymptotic standard errors from the Jacobian of the least-squares fit."""
    dof = max(1, residuals.size - n_params)
    s2 = float(np.sum(residuals ** 2)) / dof
    cov = np.linalg.pinv(jac.T @ jac) * s2
    return np.sqrt(np.clip(np.diag(cov), 0.0, None))


def _ratio(numerator, denominator):
    if denominator == 0:
        return math.inf if numerator > 0 else 0.0
    return numerator / denominator


def fit_sir(observed_I, observed_R, population, initial_guess=(0.3, 0.1)):
    """Fit beta and gamma of the SIR model to observed I and R series.

    Returns
    -------
    dict
        Keys: model, names, values, errors, R0, rmse, success, fitted_I,
        fitted_R.
    """
    obs_i, obs_r = _prepare(observed_I, observed_R)
    population = float(population)
    n_days = obs_i.size - 1
    i0 = max(float(obs_i[0]), 0.0)
    r0 = max(float(obs_r[0]), 0.0)
    if i0 + r0 >= population:
        raise ValueError("initial infected + recovered exceed the population")
    weight = _weight(obs_i, obs_r)

    def simulate(params):
        beta, gamma = params
        cfg = {
            "N": population, "beta": beta, "gamma": gamma,
            "S0": population - i0 - r0, "I0": i0, "R0": r0,
            "days": n_days, "dt": 1.0,
        }
        return SIRModel(cfg).run_simulation()

    def residuals(params):
        sim = simulate(params)
        return np.concatenate([sim["I"] - obs_i, sim["R"] - obs_r]) * weight

    result = least_squares(
        residuals,
        x0=np.asarray(initial_guess, dtype=float),
        bounds=([0.0, 0.0], [5.0, 5.0]),
    )
    fitted = simulate(result.x)
    errors = _standard_errors(result.jac, result.fun, 2)
    beta, gamma = result.x
    rmse = float(np.sqrt(np.mean((result.fun / weight) ** 2)))
    return {
        "model": "SIR",
        "names": ["beta", "gamma"],
        "values": [float(beta), float(gamma)],
        "errors": [float(errors[0]), float(errors[1])],
        "R0": float(_ratio(beta, gamma)),
        "rmse": rmse,
        "success": bool(result.success),
        "fitted_I": fitted["I"],
        "fitted_R": fitted["R"],
    }


def fit_seir(observed_E, observed_I, observed_R, population, initial_guess=(0.3, 0.2, 0.1)):
    """Fit beta, sigma and gamma of the SEIR model (contact rate r fixed to 1).

    The exposed series is used only to initialize the E compartment; the fit
    targets I and R.
    """
    obs_e, obs_i, obs_r = _prepare(observed_E, observed_I, observed_R)
    population = float(population)
    n_days = obs_i.size - 1
    e0 = max(float(obs_e[0]), 0.0)
    i0 = max(float(obs_i[0]), 0.0)
    r0 = max(float(obs_r[0]), 0.0)
    if e0 + i0 + r0 >= population:
        raise ValueError("initial compartments exceed the population")
    weight = _weight(obs_i, obs_r)

    def simulate(params):
        beta, sigma, gamma = params
        cfg = {
            "N": population, "beta": beta, "sigma": sigma, "gamma": gamma, "r": 1.0,
            "S0": population - e0 - i0 - r0, "E0": e0, "I0": i0, "R0": r0,
            "days": n_days, "dt": 1.0,
        }
        return SEIRModel(cfg).run_simulation()

    def residuals(params):
        sim = simulate(params)
        return np.concatenate([sim["I"] - obs_i, sim["R"] - obs_r]) * weight

    result = least_squares(
        residuals,
        x0=np.asarray(initial_guess, dtype=float),
        bounds=([0.0, 0.01, 0.01], [5.0, 5.0, 5.0]),
    )
    fitted = simulate(result.x)
    errors = _standard_errors(result.jac, result.fun, 3)
    beta, sigma, gamma = result.x
    rmse = float(np.sqrt(np.mean((result.fun / weight) ** 2)))
    return {
        "model": "SEIR",
        "names": ["beta", "sigma", "gamma"],
        "values": [float(beta), float(sigma), float(gamma)],
        "errors": [float(e) for e in errors],
        "R0": float(_ratio(beta, gamma)),
        "rmse": rmse,
        "success": bool(result.success),
        "fitted_I": fitted["I"],
        "fitted_R": fitted["R"],
    }


def estimate_all(series, population):
    """Fit SIR and SEIR models; failures are logged and skipped.

    Parameters
    ----------
    series : dict
        Keys 'E', 'I', 'R' with observed daily arrays.
    population : float
        Total population N.
    """
    results = []
    try:
        results.append(fit_sir(series["I"], series["R"], population))
    except (ValueError, RuntimeError) as exc:
        logger.error("SIR parameter estimation failed: %s", exc)
    try:
        results.append(fit_seir(series["E"], series["I"], series["R"], population))
    except (ValueError, RuntimeError) as exc:
        logger.error("SEIR parameter estimation failed: %s", exc)
    return results


def write_parameter_estimation(path, results):
    """Write fitted parameters, standard errors and fit statistics to a text file."""
    ensure_parent_dir(path)
    lines = ["Parameter estimation results (least squares on Hubei data)", "=" * 60, ""]
    for res in results:
        lines.append(f"Model: {res['model']}")
        for name, value, error in zip(res["names"], res["values"], res["errors"]):
            lines.append(f"  {name} = {value:.6f} +/- {error:.6f}")
        lines.append(f"  R0 (beta/gamma) = {res['R0']:.4f}")
        lines.append(f"  RMSE (I and R combined) = {res['rmse']:.4f}")
        lines.append(f"  optimizer converged = {res['success']}")
        lines.append(f"  observations fitted = {len(res['fitted_I'])} days")
        lines.append("")
    if not results:
        lines.append("No parameter estimation results available.")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return path
