"""Least-squares parameter estimation for the SIR and SEIR models."""

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

from validation import check_positive

PENALTY = 1e3
SIR_STARTS = ([0.3, 0.1], [0.1, 0.05], [1.0, 0.5])
SIR_LOWER = [1e-6, 1e-6]
SIR_UPPER = [5.0, 5.0]
SEIR_STARTS = ([0.3, 0.2, 0.1], [0.1, 0.1, 0.05], [1.0, 0.5, 0.3])
SEIR_LOWER = [1e-6, 1e-6, 1e-6]
SEIR_UPPER = [5.0, 5.0, 5.0]


def _sir_rhs(population, beta, gamma):
    def rhs(_t, y):
        s, i, _r = y
        new = beta * s * i / population
        return np.array([-new, new - gamma * i, gamma * i])
    return rhs


def _seir_rhs(population, beta, sigma, gamma):
    def rhs(_t, y):
        s, e, i, _r = y
        new = beta * s * i / population
        return np.array([-new, new - sigma * e, sigma * e - gamma * i, gamma * i])
    return rhs


def _integrate(rhs, y0, n_points):
    """Integrate on the daily grid 0..n_points-1; raises RuntimeError on failure."""
    t_eval = np.arange(n_points, dtype=float)
    sol = solve_ivp(rhs, (0.0, float(n_points - 1)), y0, t_eval=t_eval,
                    method="LSODA", rtol=1e-6, atol=1.0)
    if not sol.success or sol.y.shape[1] != n_points or not np.all(np.isfinite(sol.y)):
        raise RuntimeError(f"ODE integration failed: {sol.message}")
    return sol.y


def _observations(data, keys):
    """Extract and validate the observed series named in keys."""
    arrays = []
    for key in keys:
        if key not in data:
            raise ValueError(f"missing observed series '{key}'")
        arr = np.asarray(data[key], dtype=float)
        if arr.ndim != 1 or arr.size < 3 or not np.all(np.isfinite(arr)):
            raise ValueError(f"series '{key}' must be a finite 1-D array with >= 3 points")
        arrays.append(arr)
    if len({arr.size for arr in arrays}) != 1:
        raise ValueError("observed series have different lengths")
    return arrays


def _sir_residuals(params, n_points, y0, obs_i, obs_r, population):
    beta, gamma = params
    try:
        y = _integrate(_sir_rhs(population, beta, gamma), y0, n_points)
    except (RuntimeError, ValueError):
        return np.full(2 * n_points, PENALTY)
    return np.concatenate([(y[1] - obs_i) / population, (y[2] - obs_r) / population])


def _seir_residuals(params, n_points, y0, obs_i, obs_r, population):
    beta, sigma, gamma = params
    try:
        y = _integrate(_seir_rhs(population, beta, sigma, gamma), y0, n_points)
    except (RuntimeError, ValueError):
        return np.full(2 * n_points, PENALTY)
    return np.concatenate([(y[2] - obs_i) / population, (y[3] - obs_r) / population])


def _fit_least_squares(residual_fn, starts, lower, upper):
    """Try several starts and two trust-region methods; return the best result."""
    best = None
    best_method = None
    for x0 in starts:
        for method in ("trf", "dogbox"):
            try:
                result = least_squares(residual_fn, x0, bounds=(lower, upper),
                                       method=method, x_scale="jac", max_nfev=500)
            except (ValueError, RuntimeError, np.linalg.LinAlgError):
                continue
            if best is None or result.cost < best.cost:
                best, best_method = result, method
    if best is None:
        raise RuntimeError("all parameter estimation attempts failed")
    return best, best_method


def _standard_errors(result, n_params):
    """Standard errors from the Gauss-Newton covariance estimate s^2 (J^T J)^-1."""
    dof = max(result.fun.size - n_params, 1)
    s2 = 2.0 * result.cost / dof
    cov = s2 * np.linalg.pinv(result.jac.T @ result.jac)
    return np.sqrt(np.abs(np.diag(cov)))


def _summarise(model, names, result, method, errors, fitted, obs_i, obs_r):
    params = {name: float(value) for name, value in zip(names, result.x)}
    std_errors = {name: float(err) for name, err in zip(names, errors)}
    rmse_i = float(np.sqrt(np.mean((fitted["I"] - obs_i) ** 2)))
    rmse_r = float(np.sqrt(np.mean((fitted["R"] - obs_r) ** 2)))
    ss_tot = float(np.sum((obs_i - obs_i.mean()) ** 2))
    ss_res = float(np.sum((fitted["I"] - obs_i) ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else float("nan")
    return {
        "model": model,
        "parameters": params,
        "std_errors": std_errors,
        "R0": params["beta"] / params["gamma"],
        "method": method,
        "success": bool(result.success),
        "cost": float(result.cost),
        "rmse_I": rmse_i,
        "rmse_R": rmse_r,
        "r2_I": r2,
        "fitted": fitted,
    }


def estimate_sir(data, population):
    """Fit beta and gamma of the SIR model to daily I and R data.

    data: dict with arrays "S", "I", "R" (daily values). Returns a summary dict.
    """
    population = check_positive("population", population)
    obs_s, obs_i, obs_r = _observations(data, ("S", "I", "R"))
    n_points = obs_i.size
    y0 = [obs_s[0], max(obs_i[0], 1.0), obs_r[0]]
    result, method = _fit_least_squares(
        lambda p: _sir_residuals(p, n_points, y0, obs_i, obs_r, population),
        SIR_STARTS, SIR_LOWER, SIR_UPPER,
    )
    beta, gamma = result.x
    trajectory = _integrate(_sir_rhs(population, beta, gamma), y0, n_points)
    fitted = {"S": trajectory[0], "I": trajectory[1], "R": trajectory[2]}
    errors = _standard_errors(result, 2)
    return _summarise("SIR", ("beta", "gamma"), result, method, errors,
                      fitted, obs_i, obs_r)


def estimate_seir(data, population):
    """Fit beta, sigma and gamma of the SEIR model to daily I and R data."""
    population = check_positive("population", population)
    obs_s, obs_e, obs_i, obs_r = _observations(data, ("S", "E", "I", "R"))
    n_points = obs_i.size
    y0 = [obs_s[0], obs_e[0], max(obs_i[0], 1.0), obs_r[0]]
    result, method = _fit_least_squares(
        lambda p: _seir_residuals(p, n_points, y0, obs_i, obs_r, population),
        SEIR_STARTS, SEIR_LOWER, SEIR_UPPER,
    )
    beta, sigma, gamma = result.x
    trajectory = _integrate(_seir_rhs(population, beta, sigma, gamma), y0, n_points)
    fitted = {"S": trajectory[0], "E": trajectory[1], "I": trajectory[2],
              "R": trajectory[3]}
    errors = _standard_errors(result, 3)
    return _summarise("SEIR", ("beta", "sigma", "gamma"), result, method, errors,
                      fitted, obs_i, obs_r)


def write_parameter_estimation(estimates, path):
    """Write fitted parameter values, standard errors and fit statistics to a text file."""
    from pathlib import Path

    lines = [
        "Parameter estimation results",
        "Method: nonlinear least squares (trf/dogbox), fitted to daily I and R counts",
        "",
    ]
    for est in estimates:
        lines.append(f"Model: {est['model']}")
        for name, value in est["parameters"].items():
            err = est["std_errors"][name]
            rel = err / abs(value) if value != 0 else float("nan")
            lines.append(f"  {name}: value = {value:.6f}, standard error = {err:.6f}, "
                         f"relative error = {rel:.2%}")
        lines.append(f"  R0 (beta/gamma) = {est['R0']:.4f}")
        lines.append(f"  RMSE(I) = {est['rmse_I']:.2f}, RMSE(R) = {est['rmse_R']:.2f}")
        lines.append(f"  R^2(I) = {est['r2_I']:.4f}")
        lines.append(f"  optimizer = {est['method']}, converged = {est['success']}, "
                     f"cost = {est['cost']:.6e}")
        lines.append("")
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    return out
