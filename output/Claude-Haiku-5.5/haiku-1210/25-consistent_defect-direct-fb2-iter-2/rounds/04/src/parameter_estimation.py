"""Least-squares parameter estimation for SI, SIR and SEIR models."""

import logging

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

from config import write_text_file

logger = logging.getLogger(__name__)

PARAM_NAMES = {"SI": ("beta",), "SIR": ("beta", "gamma"),
               "SEIR": ("beta", "sigma", "gamma")}
# Row index of each observable in the simulated state array
OBSERVED_INDEX = {"SI": {"I": 1}, "SIR": {"I": 1, "R": 2}, "SEIR": {"I": 2, "R": 3}}
DEFAULT_GUESS = {"beta": 0.3, "sigma": 0.2, "gamma": 0.1}
PARAM_BOUNDS = (1e-6, 5.0)
START_MULTIPLIERS = (1.0, 0.3, 3.0)  # multi-start to mitigate convergence problems


def simulate(model_name, params, N, init, n_days):
    """
    Integrate a model on the daily grid 0..n_days.

    init: dict with I0, and optionally E0 and R0. Returns array (n_vars, n_days+1).
    """
    if model_name not in PARAM_NAMES:
        raise ValueError(f"Unknown model: {model_name}")
    beta = float(params["beta"])
    I0 = float(init["I0"])
    R0 = float(init.get("R0", 0.0))
    E0 = float(init.get("E0", 0.0))
    t_eval = np.arange(n_days + 1, dtype=float)

    if model_name == "SI":
        y0 = [N - I0, I0]

        def rhs(_t, y):
            new = beta * y[0] * y[1] / N
            return [-new, new]
    elif model_name == "SIR":
        gamma = float(params["gamma"])
        y0 = [N - I0 - R0, I0, R0]

        def rhs(_t, y):
            new = beta * y[0] * y[1] / N
            return [-new, new - gamma * y[1], gamma * y[1]]
    else:
        sigma = float(params["sigma"])
        gamma = float(params["gamma"])
        y0 = [N - E0 - I0 - R0, E0, I0, R0]

        def rhs(_t, y):
            new = beta * y[0] * y[2] / N
            return [-new, new - sigma * y[1], sigma * y[1] - gamma * y[2], gamma * y[2]]

    sol = solve_ivp(rhs, (0.0, float(n_days)), y0, t_eval=t_eval,
                    method="LSODA", rtol=1e-6, atol=1e-6)
    if not sol.success or sol.y.shape[1] != n_days + 1:
        raise RuntimeError(f"ODE integration failed: {sol.message}")
    return sol.y


def estimate_model(model_name, observed, N, init, n_days, guesses=None):
    """
    Fit the model parameters to observed daily series by nonlinear least squares.

    observed: dict with keys among "I" and "R" (arrays of length n_days+1).
    Residuals are scaled per observable. Standard errors come from the Jacobian
    at the optimum. Returns a dict with params, std_errors, rmse, fitted curves, R0.
    """
    names = PARAM_NAMES[model_name]
    obs_index = OBSERVED_INDEX[model_name]
    n_t = n_days + 1
    data = {}
    for key in obs_index:
        if key not in observed:
            raise ValueError(f"Observed series '{key}' is required for {model_name}")
        values = np.asarray(observed[key], dtype=float)
        if values.size < n_t:
            raise ValueError(f"Observed series '{key}' has {values.size} points, need {n_t}")
        data[key] = values[:n_t]
    scales = {k: max(float(np.max(np.abs(v))), 1.0) for k, v in data.items()}
    penalty = np.full(len(obs_index) * n_t, 1e3)

    def residuals(x):
        try:
            sim = simulate(model_name, dict(zip(names, x)), N, init, n_days)
        except Exception:  # failed integration is penalized, not fatal
            return penalty
        return np.concatenate([(sim[idx] - data[k]) / scales[k]
                               for k, idx in obs_index.items()])

    base = dict(DEFAULT_GUESS)
    base.update(guesses or {})
    lower = np.full(len(names), PARAM_BOUNDS[0])
    upper = np.full(len(names), PARAM_BOUNDS[1])
    best = None
    for mult in START_MULTIPLIERS:
        x0 = np.clip([base[name] * mult for name in names], lower * 1.01, upper * 0.99)
        try:
            fit = least_squares(residuals, x0, bounds=(lower, upper), method="trf")
        except Exception as exc:
            logger.warning("%s start multiplier %.1f failed: %s", model_name, mult, exc)
            continue
        if best is None or fit.cost < best.cost:
            best = fit
    if best is None:
        raise RuntimeError(f"Parameter estimation failed for {model_name}")

    params = dict(zip(names, best.x.tolist()))
    m = best.fun.size
    n = len(names)
    dof = max(m - n, 1)
    s2 = 2.0 * best.cost / dof
    try:
        cov = np.linalg.pinv(best.jac.T @ best.jac) * s2
        std = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        std = np.full(n, np.nan)

    sim = simulate(model_name, params, N, init, n_days)
    fitted = {k: sim[idx] for k, idx in obs_index.items()}
    rmse = {k: float(np.sqrt(np.mean((fitted[k] - data[k]) ** 2))) for k in obs_index}
    r0 = params["beta"] / params["gamma"] if "gamma" in params and params["gamma"] > 0 else None
    return {
        "model": model_name,
        "params": params,
        "std_errors": dict(zip(names, std.tolist())),
        "rmse": rmse,
        "cost": float(best.cost),
        "success": bool(best.success),
        "R0": r0,
        "fitted": fitted,
    }


def write_estimation_report(results, path, population, n_days):
    """Write fitted parameters, standard errors and fit errors to a text file."""
    lines = [
        "Parameter estimation results (least squares on daily Hubei COVID-19 data)",
        f"Population N = {population}",
        f"Days fitted = {n_days}",
        "",
    ]
    for res in results:
        lines.append(f"Model: {res['model']}")
        for name, value in res["params"].items():
            std = res["std_errors"][name]
            lines.append(f"  {name} = {value:.6f} +/- {std:.6f} (standard error)")
        if res["R0"] is not None:
            lines.append(f"  R0 (beta/gamma) = {res['R0']:.4f}")
        for key, value in res["rmse"].items():
            lines.append(f"  RMSE[{key}] = {value:.4f}")
        lines.append(f"  cost = {res['cost']:.6e}, converged = {res['success']}")
        lines.append("")
    return write_text_file("\n".join(lines), path)
