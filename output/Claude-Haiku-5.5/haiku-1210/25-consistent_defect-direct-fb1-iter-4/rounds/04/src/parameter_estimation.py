"""Parameter estimation for the SIR and SEIR models fitted to observed data."""

import logging
import math
import os

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares

logger = logging.getLogger(__name__)

SIR_STARTS = [(0.3, 0.1), (0.1, 0.05), (0.6, 0.2), (1.0, 0.5)]
SEIR_STARTS = [(0.3, 0.2, 0.1), (0.1, 0.1, 0.05), (0.6, 0.3, 0.2), (1.0, 0.5, 0.3)]
PARAM_UPPER = 10.0


def _sir_rhs(y, t, beta, gamma, N):
    S, I, R = y
    new = beta * S * I / N
    return [-new, new - gamma * I, gamma * I]


def _seir_rhs(y, t, beta, sigma, gamma, N):
    S, E, I, R = y
    new = beta * S * I / N
    return [-new, new - sigma * E, sigma * E - gamma * I, gamma * I]


def simulate_sir(beta, gamma, N, S0, I0, R0, t):
    """Integrate the SIR model on the time grid ``t``. Returns (S, I, R) arrays."""
    sol = odeint(_sir_rhs, [S0, I0, R0], t, args=(beta, gamma, N))
    return sol[:, 0], sol[:, 1], sol[:, 2]


def simulate_seir(beta, sigma, gamma, N, S0, E0, I0, R0, t):
    """Integrate the SEIR model on the time grid ``t``. Returns (S, E, I, R) arrays."""
    sol = odeint(_seir_rhs, [S0, E0, I0, R0], t, args=(beta, sigma, gamma, N))
    return sol[:, 0], sol[:, 1], sol[:, 2], sol[:, 3]


def _prepare_observations(*series):
    arrays = [np.asarray(s, dtype=float) for s in series]
    length = arrays[0].shape[0]
    if length < 4:
        raise ValueError("At least 4 observations are required for parameter estimation.")
    for arr in arrays:
        if arr.shape != (length,) or not np.all(np.isfinite(arr)):
            raise ValueError("Observed series must be finite and of equal length.")
    return arrays


def _metrics(observed, predicted):
    diff = np.asarray(observed, dtype=float) - np.asarray(predicted, dtype=float)
    return float(np.mean(diff ** 2)), float(np.mean(np.abs(diff)))


def _standard_errors(jac, residuals, n_params):
    dof = max(residuals.size - n_params, 1)
    sigma2 = float(np.sum(residuals ** 2)) / dof
    try:
        cov = sigma2 * np.linalg.pinv(jac.T @ jac)
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except (np.linalg.LinAlgError, ValueError):
        return np.full(n_params, np.nan)


def _multistart_fit(residual_fn, starts):
    """Least-squares fit from several starting points; returns the lowest-cost result."""
    best = None
    lower = np.zeros(len(starts[0]))
    upper = np.full(len(starts[0]), PARAM_UPPER)
    for start in starts:
        try:
            result = least_squares(
                residual_fn,
                np.asarray(start, dtype=float),
                bounds=(lower, upper),
                x_scale="jac",
                method="trf",
            )
        except (ValueError, FloatingPointError, RuntimeError) as exc:
            logger.warning("Fit from start %s failed: %s", start, exc)
            continue
        if best is None or result.cost < best.cost:
            best = result
    if best is None:
        raise RuntimeError("Parameter estimation failed for all starting points.")
    return best


def fit_sir(I_obs, R_obs, N):
    """Fit beta and gamma of the SIR model to active infections I and removed R.

    Returns a dict with the fitted parameters, their standard errors, the basic
    reproduction number, the initial conditions used, predictions and errors.
    """
    I_obs, R_obs = _prepare_observations(I_obs, R_obs)
    N = float(N)
    t = np.arange(I_obs.size, dtype=float)
    I0 = max(float(I_obs[0]), 1.0)
    R0 = max(float(R_obs[0]), 0.0)
    S0 = N - I0 - R0
    if S0 <= 0:
        raise ValueError("Initial susceptible count is non-positive; check N and the data.")

    def residuals(p):
        _, I_pred, R_pred = simulate_sir(p[0], p[1], N, S0, I0, R0, t)
        return np.concatenate([I_pred - I_obs, R_pred - R_obs])

    best = _multistart_fit(residuals, SIR_STARTS)
    beta, gamma = (float(v) for v in best.x)
    _, I_pred, R_pred = simulate_sir(beta, gamma, N, S0, I0, R0, t)
    se = _standard_errors(best.jac, best.fun, 2)
    mse_I, mae_I = _metrics(I_obs, I_pred)
    mse_R, mae_R = _metrics(R_obs, R_pred)
    return {
        "model": "SIR",
        "beta": beta,
        "gamma": gamma,
        "beta_se": float(se[0]),
        "gamma_se": float(se[1]),
        "basic_reproduction_number": beta / gamma if gamma > 0 else math.inf,
        "N": N,
        "S0": S0,
        "I0": I0,
        "R_init": R0,
        "t": t,
        "I_pred": I_pred,
        "R_pred": R_pred,
        "mse_I": mse_I,
        "mae_I": mae_I,
        "mse_R": mse_R,
        "mae_R": mae_R,
        "rmse": math.sqrt((mse_I + mse_R) / 2.0),
        "cost": float(best.cost),
        "success": bool(best.success),
    }


def fit_seir(E_obs, I_obs, R_obs, N):
    """Fit beta (effective contact-weighted), sigma and gamma of the SEIR model.

    The exposed series only provides the initial condition; the fit uses I and R.
    """
    E_obs, I_obs, R_obs = _prepare_observations(E_obs, I_obs, R_obs)
    N = float(N)
    t = np.arange(I_obs.size, dtype=float)
    E0 = max(float(E_obs[0]), 0.0)
    I0 = max(float(I_obs[0]), 1.0)
    R0 = max(float(R_obs[0]), 0.0)
    S0 = N - E0 - I0 - R0
    if S0 <= 0:
        raise ValueError("Initial susceptible count is non-positive; check N and the data.")

    def residuals(p):
        _, _, I_pred, R_pred = simulate_seir(p[0], p[1], p[2], N, S0, E0, I0, R0, t)
        return np.concatenate([I_pred - I_obs, R_pred - R_obs])

    best = _multistart_fit(residuals, SEIR_STARTS)
    beta, sigma, gamma = (float(v) for v in best.x)
    _, _, I_pred, R_pred = simulate_seir(beta, sigma, gamma, N, S0, E0, I0, R0, t)
    se = _standard_errors(best.jac, best.fun, 3)
    mse_I, mae_I = _metrics(I_obs, I_pred)
    mse_R, mae_R = _metrics(R_obs, R_pred)
    return {
        "model": "SEIR",
        "beta": beta,
        "sigma": sigma,
        "gamma": gamma,
        "beta_se": float(se[0]),
        "sigma_se": float(se[1]),
        "gamma_se": float(se[2]),
        "basic_reproduction_number": beta / gamma if gamma > 0 else math.inf,
        "N": N,
        "S0": S0,
        "E0": E0,
        "I0": I0,
        "R_init": R0,
        "t": t,
        "I_pred": I_pred,
        "R_pred": R_pred,
        "mse_I": mse_I,
        "mae_I": mae_I,
        "mse_R": mse_R,
        "mae_R": mae_R,
        "rmse": math.sqrt((mse_I + mse_R) / 2.0),
        "cost": float(best.cost),
        "success": bool(best.success),
    }


def _fmt(value):
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return "inf/nan"
    return f"{value:.6g}"


def write_estimation_report(path, sir_fit, seir_fit, N, n_days, source):
    """Write output/results/parameter_estimation.txt with fitted values and errors."""
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    lines = [
        "Parameter estimation results",
        "============================",
        f"Data source: {source}",
        f"Population N: {N:.0f}",
        f"Observation days: {n_days}",
        "Fitting target: daily active infections I and cumulative removed R",
        "",
        "SIR model",
        "---------",
        f"beta  = {_fmt(sir_fit['beta'])} (standard error {_fmt(sir_fit['beta_se'])})",
        f"gamma = {_fmt(sir_fit['gamma'])} (standard error {_fmt(sir_fit['gamma_se'])})",
        f"Basic reproduction number R0 = beta/gamma = {_fmt(sir_fit['basic_reproduction_number'])}",
        f"Infectious series: MSE = {_fmt(sir_fit['mse_I'])}, MAE = {_fmt(sir_fit['mae_I'])}",
        f"Removed series:    MSE = {_fmt(sir_fit['mse_R'])}, MAE = {_fmt(sir_fit['mae_R'])}",
        f"RMSE (combined) = {_fmt(sir_fit['rmse'])}; converged = {sir_fit['success']}",
        "",
        "SEIR model (beta is the contact-weighted transmission rate r*beta)",
        "------------------------------------------------------------------",
        f"beta  = {_fmt(seir_fit['beta'])} (standard error {_fmt(seir_fit['beta_se'])})",
        f"sigma = {_fmt(seir_fit['sigma'])} (standard error {_fmt(seir_fit['sigma_se'])})",
        f"gamma = {_fmt(seir_fit['gamma'])} (standard error {_fmt(seir_fit['gamma_se'])})",
        f"Basic reproduction number R0 = beta/gamma = {_fmt(seir_fit['basic_reproduction_number'])}",
        f"Infectious series: MSE = {_fmt(seir_fit['mse_I'])}, MAE = {_fmt(seir_fit['mae_I'])}",
        f"Removed series:    MSE = {_fmt(seir_fit['mse_R'])}, MAE = {_fmt(seir_fit['mae_R'])}",
        f"RMSE (combined) = {_fmt(seir_fit['rmse'])}; converged = {seir_fit['success']}",
        "",
    ]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return path
