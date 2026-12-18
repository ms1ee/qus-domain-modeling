"""Parameter estimation for the SIR and SEIR models fitted to real data."""

import logging

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares

from validation import interpolate_missing

logger = logging.getLogger(__name__)

_LOWER = 1e-6
_UPPER = 5.0


# ----------------------------------------------------------------------
# ODE right-hand sides and simulators
# ----------------------------------------------------------------------
def sir_rhs(y, _t, beta, gamma, n_pop):
    s, i, _ = y
    infection = beta * s * i / n_pop
    return [-infection, infection - gamma * i, gamma * i]


def seir_rhs(y, _t, beta, sigma, gamma, n_pop):
    s, e, i, _ = y
    infection = beta * s * i / n_pop
    return [-infection, infection - sigma * e, sigma * e - gamma * i, gamma * i]


def predict_sir(beta, gamma, n_pop, init, n_points):
    """Simulate the SIR model on daily points 0..n_points-1."""
    t = np.arange(n_points, dtype=float)
    sol = odeint(sir_rhs, list(init), t, args=(beta, gamma, n_pop))
    return {"S": sol[:, 0], "I": sol[:, 1], "R": sol[:, 2]}


def predict_seir(beta, sigma, gamma, n_pop, init, n_points):
    """Simulate the SEIR model on daily points 0..n_points-1."""
    t = np.arange(n_points, dtype=float)
    sol = odeint(seir_rhs, list(init), t, args=(beta, sigma, gamma, n_pop))
    return {"S": sol[:, 0], "E": sol[:, 1], "I": sol[:, 2], "R": sol[:, 3]}


# ----------------------------------------------------------------------
# Initial conditions
# ----------------------------------------------------------------------
def sir_initial_state(i_obs, r_obs, n_pop):
    """(S0, I0, R0) taken from the first observed day."""
    i0 = max(float(i_obs[0]), 1.0)
    r0 = max(float(r_obs[0]), 0.0)
    s0 = n_pop - i0 - r0
    if s0 <= 0:
        raise ValueError("population is too small for the initial observations")
    return s0, i0, r0


def seir_initial_state(e_obs, i_obs, r_obs, n_pop):
    """(S0, E0, I0, R0) taken from the first observed day."""
    e0 = max(float(e_obs[0]), 0.0)
    i0 = max(float(i_obs[0]), 1.0)
    r0 = max(float(r_obs[0]), 0.0)
    s0 = n_pop - e0 - i0 - r0
    if s0 <= 0:
        raise ValueError("population is too small for the initial observations")
    return s0, e0, i0, r0


# ----------------------------------------------------------------------
# Fitting helpers
# ----------------------------------------------------------------------
def _scale(values):
    return max(float(np.max(np.abs(values))), 1.0)


def _fit(residual_fn, starts, lower, upper):
    """Run least squares from several starting points and keep the best."""
    best = None
    for x0 in starts:
        try:
            res = least_squares(residual_fn, x0, bounds=(lower, upper),
                                x_scale="jac")
        except (ValueError, FloatingPointError, RuntimeError) as exc:
            logger.warning("fit from %s failed: %s", x0, exc)
            continue
        if not np.all(np.isfinite(res.fun)):
            continue
        if best is None or res.cost < best.cost:
            best = res
    if best is None:
        raise RuntimeError("parameter estimation failed for all starting points")
    if not best.success:
        logger.warning("optimiser reported: %s", best.message)
    return best


def _standard_errors(result):
    """Asymptotic standard errors from the Gauss-Newton covariance estimate."""
    n_params = result.x.size
    dof = max(result.fun.size - n_params, 1)
    s2 = 2.0 * result.cost / dof
    try:
        cov = s2 * np.linalg.pinv(result.jac.T @ result.jac)
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        return np.full(n_params, np.nan)


def _rmse(a, b):
    return float(np.sqrt(np.mean((np.asarray(a) - np.asarray(b)) ** 2)))


def _as_series(name, values):
    arr = interpolate_missing(values)
    if arr.ndim != 1:
        raise ValueError(f"{name} must be one-dimensional")
    return arr


# ----------------------------------------------------------------------
# Public estimators
# ----------------------------------------------------------------------
def estimate_sir(i_obs, r_obs, n_pop):
    """Fit beta and gamma of the SIR model to observed I and R.

    Returns:
        dict with keys model, parameters, std_errors, relative_errors, R0,
        rmse_I, rmse_R, cost, success, fitted (S, I, R arrays).
    """
    i_arr = _as_series("I", i_obs)
    r_arr = _as_series("R", r_obs)
    if i_arr.size != r_arr.size:
        raise ValueError("I and R series must have the same length")
    if i_arr.size < 5:
        raise ValueError("at least 5 observations are required for fitting")
    init = sir_initial_state(i_arr, r_arr, n_pop)
    scale_i, scale_r = _scale(i_arr), _scale(r_arr)

    def residuals(p):
        sol = odeint(sir_rhs, list(init), np.arange(i_arr.size, dtype=float),
                     args=(p[0], p[1], n_pop))
        return np.concatenate([(sol[:, 1] - i_arr) / scale_i,
                               (sol[:, 2] - r_arr) / scale_r])

    starts = [[b, g] for b in (0.1, 0.3, 0.6) for g in (0.05, 0.1, 0.2)]
    result = _fit(residuals, starts, [_LOWER, _LOWER], [_UPPER, _UPPER])
    beta, gamma = (float(v) for v in result.x)
    se = _standard_errors(result)
    fitted = predict_sir(beta, gamma, n_pop, init, i_arr.size)
    return {
        "model": "SIR",
        "parameters": {"beta": beta, "gamma": gamma},
        "std_errors": {"beta": float(se[0]), "gamma": float(se[1])},
        "relative_errors": {
            "beta": _relative(se[0], beta),
            "gamma": _relative(se[1], gamma),
        },
        "R0": beta / gamma,
        "rmse_I": _rmse(fitted["I"], i_arr),
        "rmse_R": _rmse(fitted["R"], r_arr),
        "cost": float(result.cost),
        "success": bool(result.success),
        "fitted": fitted,
    }


def estimate_seir(e_obs, i_obs, r_obs, n_pop):
    """Fit beta, sigma and gamma of the SEIR model to observed E, I and R.

    Returns:
        dict with the same structure as :func:`estimate_sir` (fitted holds
        S, E, I, R arrays).
    """
    e_arr = _as_series("E", e_obs)
    i_arr = _as_series("I", i_obs)
    r_arr = _as_series("R", r_obs)
    if not (e_arr.size == i_arr.size == r_arr.size):
        raise ValueError("E, I and R series must have the same length")
    if e_arr.size < 5:
        raise ValueError("at least 5 observations are required for fitting")
    init = seir_initial_state(e_arr, i_arr, r_arr, n_pop)
    scale_e, scale_i, scale_r = _scale(e_arr), _scale(i_arr), _scale(r_arr)

    def residuals(p):
        sol = odeint(seir_rhs, list(init), np.arange(e_arr.size, dtype=float),
                     args=(p[0], p[1], p[2], n_pop))
        return np.concatenate([(sol[:, 1] - e_arr) / scale_e,
                               (sol[:, 2] - i_arr) / scale_i,
                               (sol[:, 3] - r_arr) / scale_r])

    starts = [[b, s, g] for b in (0.2, 0.5) for s in (0.1, 0.3)
              for g in (0.05, 0.2)]
    result = _fit(residuals, starts, [_LOWER] * 3, [_UPPER] * 3)
    beta, sigma, gamma = (float(v) for v in result.x)
    se = _standard_errors(result)
    fitted = predict_seir(beta, sigma, gamma, n_pop, init, e_arr.size)
    return {
        "model": "SEIR",
        "parameters": {"beta": beta, "sigma": sigma, "gamma": gamma},
        "std_errors": {"beta": float(se[0]), "sigma": float(se[1]),
                       "gamma": float(se[2])},
        "relative_errors": {
            "beta": _relative(se[0], beta),
            "sigma": _relative(se[1], sigma),
            "gamma": _relative(se[2], gamma),
        },
        "R0": beta / gamma,
        "rmse_I": _rmse(fitted["I"], i_arr),
        "rmse_R": _rmse(fitted["R"], r_arr),
        "cost": float(result.cost),
        "success": bool(result.success),
        "fitted": fitted,
    }


def _relative(std_error, value):
    if value == 0 or not np.isfinite(std_error):
        return float("nan")
    return float(std_error / abs(value))


def write_estimation_report(fits, path):
    """Write fitted parameters, errors and fit statistics to a text file."""
    lines = ["Parameter estimation results", "=" * 60]
    for fit in fits:
        lines.append(f"Model: {fit['model']}")
        for name, value in fit["parameters"].items():
            se = fit["std_errors"][name]
            rel = fit["relative_errors"][name]
            lines.append(
                f"  {name} = {value:.6g} +/- {se:.3g} "
                f"(relative error {rel:.2%})"
            )
        lines.append(f"  R0 (beta/gamma) = {fit['R0']:.4f}")
        lines.append(f"  RMSE infectious = {fit['rmse_I']:.2f}")
        lines.append(f"  RMSE recovered  = {fit['rmse_R']:.2f}")
        lines.append(f"  optimiser converged = {fit['success']}")
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return path
