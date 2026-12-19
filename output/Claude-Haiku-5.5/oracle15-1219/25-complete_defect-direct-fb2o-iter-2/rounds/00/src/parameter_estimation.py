"""Parameter estimation for the SIR and SEIR models fitted to observed daily data.

Two algorithms are run for every fit: a trust-region least-squares solver and
Nelder-Mead on the sum of squared residuals. The better solution is kept.
"""

import logging
from pathlib import Path

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares, minimize

logger = logging.getLogger(__name__)

PENALTY = 1e6


def initial_conditions(i_obs, r_obs, e_obs=None):
    """Derive model initial conditions from the first observed day.

    The infectious count is floored at 1 so that the epidemic can start.

    Returns:
        dict: keys "I0", "R0", "E0".
    """
    i0 = max(float(i_obs[0]), 1.0)
    r0 = max(float(r_obs[0]), 0.0)
    e0 = max(float(e_obs[0]), 0.0) if e_obs is not None else 0.0
    return {"I0": i0, "R0": r0, "E0": e0}


def _integrate(rhs, y0, n):
    """Integrate on the daily grid 0..n-1; return None if the solver fails."""
    t_eval = np.arange(n, dtype=float)
    sol = solve_ivp(rhs, (0.0, float(n - 1)), y0, t_eval=t_eval, method="LSODA",
                    rtol=1e-6, atol=1e-3)
    if not sol.success or sol.y.shape[1] != n or not np.all(np.isfinite(sol.y)):
        return None
    return sol.y


def _simulate_sir(theta, n, population, i0, r0):
    """Return the (I, R) trajectories of the SIR model for parameters theta=(beta, gamma)."""
    beta, gamma = theta

    def rhs(_t, y):
        s, i, _r = y
        new = beta * s * i / population
        return [-new, new - gamma * i, gamma * i]

    y = _integrate(rhs, [population - i0 - r0, i0, r0], n)
    return None if y is None else y[1:3]


def _simulate_seir(theta, n, population, e0, i0, r0):
    """Return the (E, I, R) trajectories of the SEIR model for theta=(beta, sigma, gamma)."""
    beta, sigma, gamma = theta

    def rhs(_t, y):
        s, e, i, _r = y
        force = beta * i * s / population
        progression = sigma * e
        return [-force, force - progression, progression - gamma * i, gamma * i]

    y = _integrate(rhs, [population - e0 - i0 - r0, e0, i0, r0], n)
    return None if y is None else y[1:4]


def _numerical_jacobian(fun, theta, rel_step=1e-6):
    """Forward-difference Jacobian of the residual vector."""
    f0 = fun(theta)
    jac = np.empty((f0.size, theta.size))
    for j in range(theta.size):
        step = rel_step * max(abs(theta[j]), 1e-3)
        shifted = theta.copy()
        shifted[j] += step
        jac[:, j] = (fun(shifted) - f0) / step
    return jac


def _fit_model(simulate, observed, p0, lower, upper, names):
    """Fit parameters by least squares and Nelder-Mead; return the best fit with statistics.

    Args:
        simulate: callable theta -> predicted array (same shape as observed) or None.
        observed: 2-D array (series x days).
        p0: initial guess.
        lower, upper: parameter bounds.
        names: parameter names.

    Returns:
        dict with keys method, params, std_errors, rmse (per series, original units),
        sse, n_obs.
    """
    observed = np.asarray(observed, dtype=float)
    scales = np.maximum(np.max(np.abs(observed), axis=1, keepdims=True), 1.0)
    p0 = np.clip(np.asarray(p0, dtype=float), lower * 1.0001, upper * 0.9999)

    def residual(theta):
        prediction = simulate(theta)
        if prediction is None or not np.all(np.isfinite(prediction)):
            return np.full(observed.size, PENALTY)
        return ((prediction - observed) / scales).ravel()

    def sse(theta):
        return float(np.sum(residual(theta) ** 2))

    candidates = []
    try:
        ls = least_squares(residual, p0, bounds=(lower, upper), method="trf",
                           x_scale="jac", max_nfev=2000)
        candidates.append(("least_squares (TRF)", ls.x, float(np.sum(ls.fun ** 2))))
    except (ValueError, RuntimeError, np.linalg.LinAlgError) as exc:
        logger.warning("least_squares failed: %s", exc)

    nm = minimize(sse, p0, method="Nelder-Mead",
                  bounds=list(zip(lower, upper)),
                  options={"maxiter": 4000, "xatol": 1e-9, "fatol": 1e-12})
    candidates.append(("Nelder-Mead", nm.x, float(nm.fun)))

    method, theta, total = min(candidates, key=lambda c: c[2])
    jac = _numerical_jacobian(residual, theta)
    dof = max(residual(theta).size - theta.size, 1)
    covariance = np.linalg.pinv(jac.T @ jac) * (total / dof)
    std_errors = np.sqrt(np.clip(np.diag(covariance), 0.0, None))

    prediction = simulate(theta)
    if prediction is None:
        rmse = np.full(observed.shape[0], np.nan)
    else:
        rmse = np.sqrt(np.mean((prediction - observed) ** 2, axis=1))

    return {
        "method": method,
        "params": dict(zip(names, map(float, theta))),
        "std_errors": dict(zip(names, map(float, std_errors))),
        "rmse": dict(zip(["series"] * len(rmse), map(float, rmse))) if False else
        [float(v) for v in rmse],
        "sse": total,
        "n_obs": int(observed.size),
    }


def fit_sir(i_obs, r_obs, population):
    """Estimate beta and gamma of the SIR model from daily I and R data.

    Args:
        i_obs: daily infectious counts.
        r_obs: daily removed counts.
        population: total population N.

    Returns:
        dict: fit results including "params" (beta, gamma), "std_errors", "rmse"
        ([I, R]), "R0_basic" (beta / gamma) and "initial" conditions.

    Raises:
        ValueError: if fewer than three observations are given.
    """
    i_obs = np.asarray(i_obs, dtype=float)
    r_obs = np.asarray(r_obs, dtype=float)
    n = len(i_obs)
    if n < 3 or len(r_obs) != n:
        raise ValueError("at least three aligned observations are required")
    init = initial_conditions(i_obs, r_obs)
    observed = np.vstack([i_obs, r_obs])

    def simulate(theta):
        return _simulate_sir(theta, n, population, init["I0"], init["R0"])

    result = _fit_model(simulate, observed, p0=[0.2, 0.1],
                        lower=np.array([1e-4, 1e-4]), upper=np.array([5.0, 2.0]),
                        names=["beta", "gamma"])
    result["R0_basic"] = result["params"]["beta"] / result["params"]["gamma"]
    result["initial"] = init
    result["model"] = "SIR"
    return result


def fit_seir(e_obs, i_obs, r_obs, population):
    """Estimate beta, sigma and gamma of the SEIR model from daily E, I and R data.

    Returns:
        dict: fit results (see ``fit_sir``) with parameters beta, sigma, gamma.
    """
    e_obs = np.asarray(e_obs, dtype=float)
    i_obs = np.asarray(i_obs, dtype=float)
    r_obs = np.asarray(r_obs, dtype=float)
    n = len(i_obs)
    if n < 3 or len(e_obs) != n or len(r_obs) != n:
        raise ValueError("at least three aligned observations are required")
    init = initial_conditions(i_obs, r_obs, e_obs)
    observed = np.vstack([e_obs, i_obs, r_obs])

    def simulate(theta):
        return _simulate_seir(theta, n, population, init["E0"], init["I0"], init["R0"])

    result = _fit_model(simulate, observed, p0=[0.3, 0.2, 0.1],
                        lower=np.array([1e-4, 1e-3, 1e-3]),
                        upper=np.array([5.0, 2.0, 2.0]),
                        names=["beta", "sigma", "gamma"])
    result["R0_basic"] = result["params"]["beta"] / result["params"]["gamma"]
    result["initial"] = init
    result["model"] = "SEIR"
    return result


def _format_fit(fit, series_names):
    """Build text lines describing one fit."""
    lines = [f"Model: {fit['model']}",
             f"Algorithm selected: {fit['method']}",
             "Parameters (value +/- standard error):"]
    for name, value in fit["params"].items():
        lines.append(f"  {name} = {value:.6g} +/- {fit['std_errors'][name]:.3g}")
    lines.append(f"Basic reproduction number R0 = beta/gamma = {fit['R0_basic']:.4f}")
    lines.append("RMSE per series (original units):")
    for name, value in zip(series_names, fit["rmse"]):
        lines.append(f"  {name}: {value:.4f}")
    lines.append(f"Sum of squared scaled residuals: {fit['sse']:.6g} "
                 f"over {fit['n_obs']} observations")
    init = fit["initial"]
    lines.append("Initial conditions: " + ", ".join(f"{k}={v:.4g}" for k, v in init.items()))
    return lines


def write_parameter_estimation(sir_fit, seir_fit, path):
    """Write the parameter estimation results to a text file.

    Args:
        sir_fit: result of ``fit_sir``.
        seir_fit: result of ``fit_seir``.
        path: output file path.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["PARAMETER ESTIMATION RESULTS", "=" * 40, ""]
    lines += _format_fit(sir_fit, ["I", "R"])
    lines += [""]
    lines += _format_fit(seir_fit, ["E", "I", "R"])
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("Wrote parameter estimation to %s", path)
