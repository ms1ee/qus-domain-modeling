"""Least-squares parameter estimation for SIR and SEIR models fitted to observed data."""

import logging

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares

logger = logging.getLogger(__name__)

SIR_BOUNDS = ([0.0, 0.0], [5.0, 5.0])
SEIR_BOUNDS = ([0.0, 0.0, 0.0], [5.0, 5.0, 5.0])
SIR_STARTS = [(0.2, 0.1), (0.5, 0.2), (1.0, 0.3), (0.1, 0.05)]
SEIR_STARTS = [(0.3, 0.2, 0.1), (0.6, 0.3, 0.2), (0.2, 0.1, 0.05)]


def _sir_rhs(y, _t, beta, gamma, n_pop):
    s, i, r = y
    new = beta * s * i / n_pop
    return [-new, new - gamma * i, gamma * i]


def _seir_rhs(y, _t, beta, sigma, gamma, n_pop):
    s, e, i, r = y
    new = beta * s * i / n_pop
    return [-new, new - sigma * e, sigma * e - gamma * i, gamma * i]


def simulate_sir(beta, gamma, n_pop, s0, i0, r0, n_days):
    """Solve the SIR ODE on daily times 0..n_days-1; returns array (n_days, 3) of S, I, R."""
    t = np.arange(n_days, dtype=float)
    return odeint(_sir_rhs, [s0, i0, r0], t, args=(beta, gamma, n_pop))


def simulate_seir(beta, sigma, gamma, n_pop, s0, e0, i0, r0, n_days):
    """Solve the SEIR ODE; returns array (n_days, 4) of S, E, I, R."""
    t = np.arange(n_days, dtype=float)
    return odeint(_seir_rhs, [s0, e0, i0, r0], t, args=(beta, sigma, gamma, n_pop))


def _validate_series(*series):
    arrays = [np.asarray(s, dtype=float).ravel() for s in series]
    if len({a.size for a in arrays}) != 1:
        raise ValueError("observed series must have equal lengths")
    if arrays[0].size < 3:
        raise ValueError("at least 3 observations are required for estimation")
    for arr in arrays:
        if not np.all(np.isfinite(arr)):
            raise ValueError("observed series contains NaN or infinite values")
    return arrays


def _std_errors(jacobian, residuals, n_params):
    """Asymptotic standard errors from the Jacobian at the optimum."""
    dof = max(residuals.size - n_params, 1)
    s2 = float(np.sum(residuals ** 2) / dof)
    try:
        cov = np.linalg.pinv(jacobian.T @ jacobian) * s2
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except (np.linalg.LinAlgError, ValueError):
        return np.full(n_params, np.nan)


def _best_fit(residual_fn, starts, bounds):
    """Multi-start least squares; returns the result with the lowest cost."""
    best = None
    for x0 in starts:
        try:
            res = least_squares(residual_fn, x0, bounds=bounds, method="trf")
        except (ValueError, FloatingPointError, RuntimeError) as exc:
            logger.warning("fit from start %s failed: %s", x0, exc)
            continue
        if best is None or res.cost < best.cost:
            best = res
    if best is None:
        raise RuntimeError("parameter estimation failed for all starting points")
    return best


def _error_metrics(i_obs, i_fit, r_obs, r_fit):
    return {
        "RMSE_I": float(np.sqrt(np.mean((i_obs - i_fit) ** 2))),
        "MAE_I": float(np.mean(np.abs(i_obs - i_fit))),
        "RMSE_R": float(np.sqrt(np.mean((r_obs - r_fit) ** 2))),
        "MAE_R": float(np.mean(np.abs(r_obs - r_fit))),
    }


def fit_sir(infected, removed, population):
    """Fit beta and gamma of the SIR model to observed active infected and removed counts.

    Returns a dict with parameters, std_errors, basic_reproduction_number, fitted curves,
    error metrics, cost and success flag.
    """
    i_obs, r_obs = _validate_series(infected, removed)
    if population <= 0:
        raise ValueError("population must be positive")
    n_days = i_obs.size
    i0 = max(float(i_obs[0]), 1.0)
    r0 = max(float(r_obs[0]), 0.0)
    s0 = population - i0 - r0
    if s0 < 0:
        raise ValueError("initial infected plus recovered exceed the population")
    scale = max(float(np.max(i_obs)), float(np.max(r_obs)), 1.0)

    def residuals(p):
        beta, gamma = p
        sol = simulate_sir(beta, gamma, population, s0, i0, r0, n_days)
        return np.concatenate([(sol[:, 1] - i_obs) / scale, (sol[:, 2] - r_obs) / scale])

    res = _best_fit(residuals, SIR_STARTS, SIR_BOUNDS)
    beta, gamma = (float(v) for v in res.x)
    sol = simulate_sir(beta, gamma, population, s0, i0, r0, n_days)
    se = _std_errors(res.jac, res.fun, 2)
    return {
        "model": "SIR",
        "parameters": {"beta": beta, "gamma": gamma},
        "std_errors": {"beta": float(se[0]), "gamma": float(se[1])},
        "basic_reproduction_number": beta / gamma if gamma > 0 else float("inf"),
        "fitted": {"S": sol[:, 0], "I": sol[:, 1], "R": sol[:, 2]},
        "errors": _error_metrics(i_obs, sol[:, 1], r_obs, sol[:, 2]),
        "cost": float(res.cost),
        "success": bool(res.success),
    }


def fit_seir(exposed, infected, removed, population):
    """Fit beta, sigma and gamma of the SEIR model to observed E, I and R series.

    Infected and removed counts drive the least-squares residuals; the exposed series
    provides the initial exposed value. beta is the lumped transmission coefficient
    (beta multiplied by contact rate).
    """
    e_obs, i_obs, r_obs = _validate_series(exposed, infected, removed)
    if population <= 0:
        raise ValueError("population must be positive")
    n_days = i_obs.size
    e0 = max(float(e_obs[0]), 0.0)
    i0 = max(float(i_obs[0]), 1.0)
    r0 = max(float(r_obs[0]), 0.0)
    s0 = population - e0 - i0 - r0
    if s0 < 0:
        raise ValueError("initial exposed, infected and recovered exceed the population")
    scale = max(float(np.max(i_obs)), float(np.max(r_obs)), 1.0)

    def residuals(p):
        beta, sigma, gamma = p
        sol = simulate_seir(beta, sigma, gamma, population, s0, e0, i0, r0, n_days)
        return np.concatenate([(sol[:, 2] - i_obs) / scale, (sol[:, 3] - r_obs) / scale])

    res = _best_fit(residuals, SEIR_STARTS, SEIR_BOUNDS)
    beta, sigma, gamma = (float(v) for v in res.x)
    sol = simulate_seir(beta, sigma, gamma, population, s0, e0, i0, r0, n_days)
    se = _std_errors(res.jac, res.fun, 3)
    return {
        "model": "SEIR",
        "parameters": {"beta": beta, "sigma": sigma, "gamma": gamma},
        "std_errors": {"beta": float(se[0]), "sigma": float(se[1]), "gamma": float(se[2])},
        "basic_reproduction_number": beta / gamma if gamma > 0 else float("inf"),
        "fitted": {"S": sol[:, 0], "E": sol[:, 1], "I": sol[:, 2], "R": sol[:, 3]},
        "errors": _error_metrics(i_obs, sol[:, 2], r_obs, sol[:, 3]),
        "cost": float(res.cost),
        "success": bool(res.success),
    }


def write_estimation_report(sir_fit, seir_fit, path):
    """Write fitted parameters, standard errors and errors to a text file."""
    lines = ["Parameter estimation results", "=" * 28, ""]
    for fit in (sir_fit, seir_fit):
        if fit is None:
            lines.extend(["fit unavailable (see log)", ""])
            continue
        lines.append(f"[{fit['model']}]")
        for name, value in fit["parameters"].items():
            se = fit["std_errors"][name]
            lines.append(f"  {name} = {value:.6f} (standard error {se:.6f})")
        lines.append(f"  basic reproduction number R0 = {fit['basic_reproduction_number']:.4f}")
        for key, value in fit["errors"].items():
            lines.append(f"  {key} = {value:.4f}")
        lines.append(f"  optimizer success = {fit['success']}, cost = {fit['cost']:.6g}")
        lines.append("")
    import os
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return path
