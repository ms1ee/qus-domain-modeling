"""Parameter estimation for the SIR and SEIR models fitted to observed data.

Two algorithms are tried for every fit (scipy least squares with bounds and
Nelder-Mead on the sum of squares); the solution with the lowest error is kept.
Standard errors come from the Gauss-Newton approximation using a numerical
Jacobian at the solution.
"""

import logging
import math

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares, minimize

logger = logging.getLogger("epidemic.estimation")

SIR_INITIAL = np.array([0.3, 0.1])
SIR_BOUNDS = (np.array([1e-4, 1e-4]), np.array([5.0, 5.0]))
SEIR_INITIAL = np.array([0.3, 0.2, 0.1])
SEIR_BOUNDS = (np.array([1e-4, 1e-3, 1e-4]), np.array([5.0, 2.0, 2.0]))
PENALTY = 1e6


def _sir_rhs(y, _t, beta, gamma, population):
    s_comp, i_comp, _ = y
    new_infections = beta * s_comp * i_comp / population
    return [-new_infections, new_infections - gamma * i_comp, gamma * i_comp]


def _seir_rhs(y, _t, beta, sigma, gamma, population):
    s_comp, e_comp, i_comp, _ = y
    new_exposed = beta * s_comp * i_comp / population
    return [-new_exposed,
            new_exposed - sigma * e_comp,
            sigma * e_comp - gamma * i_comp,
            gamma * i_comp]


def simulate_sir(params, population, initial, n_points):
    """Return the SIR trajectory (columns S, I, R) on days 0..n_points-1."""
    beta, gamma = params
    t_grid = np.arange(n_points, dtype=float)
    return odeint(_sir_rhs, initial, t_grid, args=(beta, gamma, population))


def simulate_seir(params, population, initial, n_points):
    """Return the SEIR trajectory (columns S, E, I, R) on days 0..n_points-1."""
    beta, sigma, gamma = params
    t_grid = np.arange(n_points, dtype=float)
    return odeint(_seir_rhs, initial, t_grid, args=(beta, sigma, gamma, population))


def _as_series(*arrays):
    """Validate observed arrays: equal length, at least 3 finite points."""
    converted = [np.asarray(a, dtype=float) for a in arrays]
    lengths = {a.size for a in converted}
    if len(lengths) != 1:
        raise ValueError("observed series must have the same length")
    if converted[0].size < 3:
        raise ValueError("at least 3 observations are required for estimation")
    for arr in converted:
        if not np.all(np.isfinite(arr)):
            raise ValueError("observed series contain non-finite values")
    return converted


def _numerical_jacobian(fun, x, rel_step=1e-6):
    """Central-difference Jacobian of ``fun`` at ``x``."""
    x = np.asarray(x, dtype=float)
    f0 = fun(x)
    jac = np.zeros((f0.size, x.size))
    for j in range(x.size):
        step = rel_step * max(1.0, abs(x[j]))
        x_plus = x.copy()
        x_minus = x.copy()
        x_plus[j] += step
        x_minus[j] -= step
        jac[:, j] = (fun(x_plus) - fun(x_minus)) / (2.0 * step)
    return jac


def _estimate(residual, x0, bounds):
    """Run the estimation algorithms and return the best solution.

    Returns a dict with keys x, std_errors, sse, rmse, method.
    """
    lower, upper = bounds
    start = np.clip(np.asarray(x0, dtype=float), lower, upper)

    def clipped(x):
        return residual(np.clip(x, lower, upper))

    candidates = []
    try:
        res = least_squares(clipped, start, bounds=(lower, upper), max_nfev=2000)
        candidates.append(("least_squares", np.clip(res.x, lower, upper)))
    except Exception as exc:  # algorithm failure must not abort the program
        logger.warning("least_squares estimation failed: %s", exc)
    try:
        res = minimize(lambda x: float(np.sum(clipped(x) ** 2)), start,
                       method="Nelder-Mead",
                       options={"maxiter": 4000, "xatol": 1e-8, "fatol": 1e-12})
        candidates.append(("nelder-mead", np.clip(res.x, lower, upper)))
    except Exception as exc:
        logger.warning("Nelder-Mead estimation failed: %s", exc)

    best = None
    for name, x_candidate in candidates:
        sse_candidate = float(np.sum(clipped(x_candidate) ** 2))
        if np.isfinite(sse_candidate) and (best is None or sse_candidate < best[2]):
            best = (name, x_candidate, sse_candidate)
    if best is None:
        raise RuntimeError("parameter estimation failed for all algorithms")

    method, x_best, sse = best
    m_obs = clipped(x_best).size
    jac = _numerical_jacobian(clipped, x_best)
    dof = max(m_obs - x_best.size, 1)
    try:
        cov = np.linalg.pinv(jac.T @ jac) * (sse / dof)
        std_errors = np.sqrt(np.abs(np.diag(cov)))
    except np.linalg.LinAlgError:
        std_errors = np.full(x_best.size, np.nan)
    return {
        "x": x_best,
        "std_errors": std_errors,
        "sse": sse,
        "rmse": math.sqrt(sse / m_obs),
        "method": method,
    }


def fit_sir(observed_I, observed_R, population):
    """Estimate beta and gamma of the SIR model from observed I and R.

    Initial conditions are taken from the first observation. Residuals are
    scaled by the largest observed magnitude so I and R contribute equally.
    """
    i_obs, r_obs = _as_series(observed_I, observed_R)
    population = float(population)
    n_points = i_obs.size
    initial = np.array([population - i_obs[0] - r_obs[0], i_obs[0], r_obs[0]], dtype=float)
    scale = max(float(np.max(np.abs(i_obs))), float(np.max(np.abs(r_obs))), 1.0)

    def residual(params):
        try:
            traj = simulate_sir(params, population, initial, n_points)
            if not np.all(np.isfinite(traj)):
                raise FloatingPointError("non-finite trajectory")
            return np.concatenate([(traj[:, 1] - i_obs) / scale,
                                   (traj[:, 2] - r_obs) / scale])
        except Exception:
            return np.full(2 * n_points, PENALTY)

    fit = _estimate(residual, SIR_INITIAL, SIR_BOUNDS)
    beta, gamma = fit["x"]
    predicted = simulate_sir(fit["x"], population, initial, n_points)
    return {
        "model": "SIR",
        "method": fit["method"],
        "parameters": {"beta": float(beta), "gamma": float(gamma),
                       "R0": float(beta / gamma) if gamma > 0 else float("nan")},
        "std_errors": {"beta": float(fit["std_errors"][0]),
                       "gamma": float(fit["std_errors"][1])},
        "sse": fit["sse"],
        "rmse": fit["rmse"],
        "predicted": {"S": predicted[:, 0], "I": predicted[:, 1], "R": predicted[:, 2]},
    }


def fit_seir(observed_E, observed_I, observed_R, population):
    """Estimate beta, sigma and gamma of the SEIR model from observed E, I and R."""
    e_obs, i_obs, r_obs = _as_series(observed_E, observed_I, observed_R)
    population = float(population)
    n_points = i_obs.size
    initial = np.array([population - e_obs[0] - i_obs[0] - r_obs[0],
                        e_obs[0], i_obs[0], r_obs[0]], dtype=float)
    scale = max(float(np.max(np.abs(e_obs))), float(np.max(np.abs(i_obs))),
                float(np.max(np.abs(r_obs))), 1.0)

    def residual(params):
        try:
            traj = simulate_seir(params, population, initial, n_points)
            if not np.all(np.isfinite(traj)):
                raise FloatingPointError("non-finite trajectory")
            return np.concatenate([(traj[:, 1] - e_obs) / scale,
                                   (traj[:, 2] - i_obs) / scale,
                                   (traj[:, 3] - r_obs) / scale])
        except Exception:
            return np.full(3 * n_points, PENALTY)

    fit = _estimate(residual, SEIR_INITIAL, SEIR_BOUNDS)
    beta, sigma, gamma = fit["x"]
    predicted = simulate_seir(fit["x"], population, initial, n_points)
    return {
        "model": "SEIR",
        "method": fit["method"],
        "parameters": {"beta": float(beta), "sigma": float(sigma), "gamma": float(gamma),
                       "R0": float(beta / gamma) if gamma > 0 else float("nan")},
        "std_errors": {"beta": float(fit["std_errors"][0]),
                       "sigma": float(fit["std_errors"][1]),
                       "gamma": float(fit["std_errors"][2])},
        "sse": fit["sse"],
        "rmse": fit["rmse"],
        "predicted": {"S": predicted[:, 0], "E": predicted[:, 1],
                      "I": predicted[:, 2], "R": predicted[:, 3]},
    }


def write_estimation_report(fits, path, notes=None):
    """Write fitted parameters, standard errors and error metrics to ``path``."""
    from pathlib import Path

    lines = ["Parameter estimation results", "=" * 40, ""]
    for fit in fits:
        lines.append(f"Model: {fit['model']}")
        lines.append(f"Algorithm: {fit['method']}")
        for name, value in fit["parameters"].items():
            if name in fit["std_errors"]:
                lines.append(f"  {name} = {value:.6f} +/- {fit['std_errors'][name]:.6f}")
            else:
                lines.append(f"  {name} = {value:.6f}")
        lines.append(f"  SSE (scaled residuals) = {fit['sse']:.6g}")
        lines.append(f"  RMSE (scaled residuals) = {fit['rmse']:.6g}")
        lines.append("")
    if notes:
        lines.append("Notes:")
        lines.extend(f"  - {note}" for note in notes)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return target
