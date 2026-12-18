"""Parameter estimation for SIR and SEIR models fitted to processed COVID-19 observations."""
import logging

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

logger = logging.getLogger(__name__)

RATE_LOWER = 1e-6
RATE_UPPER = 5.0


def _solve(rhs, y0, times):
    """Integrate a fraction-based ODE on the given time points. Returns None on failure."""
    try:
        sol = solve_ivp(rhs, (times[0], times[-1]), y0, t_eval=times,
                        rtol=1e-6, atol=1e-9)
    except Exception:  # numerical failure inside the solver
        return None
    if (not sol.success or sol.y.shape[1] != len(times)
            or not np.all(np.isfinite(sol.y))):
        return None
    return sol.y.T


def simulate_sir(beta, gamma, N, I0, R0, times):
    """SIR counts (S, I, R) at the given times, or None if integration fails."""
    i0 = I0 / N
    r0 = R0 / N

    def rhs(_, y):
        S, I, _R = y
        infection = beta * S * I
        return [-infection, infection - gamma * I, gamma * I]

    traj = _solve(rhs, [1.0 - i0 - r0, i0, r0], times)
    return None if traj is None else traj * N


def simulate_seir(beta, sigma, gamma, N, E0, I0, R0, times):
    """SEIR counts (S, E, I, R) at the given times, or None if integration fails."""
    e0 = E0 / N
    i0 = I0 / N
    r0 = R0 / N

    def rhs(_, y):
        S, E, I, _R = y
        infection = beta * S * I
        return [-infection, infection - sigma * E, sigma * E - gamma * I, gamma * I]

    traj = _solve(rhs, [1.0 - e0 - i0 - r0, e0, i0, r0], times)
    return None if traj is None else traj * N


def _as_series(values, name):
    arr = np.asarray(values, dtype=float).ravel()
    if arr.size < 3:
        raise ValueError(f"{name} needs at least 3 observations, got {arr.size}")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contains non-finite values")
    return arr


def _covariance(result):
    """Parameter covariance matrix from the Jacobian at the solution."""
    jac = result.jac
    dof = max(result.fun.size - result.x.size, 1)
    sigma2 = float(np.sum(result.fun ** 2)) / dof
    return np.linalg.pinv(jac.T @ jac) * sigma2


def _fit_metrics(observed, predicted):
    err = predicted - observed
    mse = float(np.mean(err ** 2))
    return {"MSE": mse, "RMSE": float(np.sqrt(mse)), "MAE": float(np.mean(np.abs(err)))}


def fit_sir(I_obs, R_obs, N, initial_guess=(0.1, 0.05)):
    """Fit beta and gamma of the SIR model to infectious and recovered counts.

    Returns a dict with beta, gamma, their standard errors, R0 and its standard error,
    fit metrics, and predicted arrays pred_I and pred_R.
    """
    I_obs = _as_series(I_obs, "I_obs")
    R_obs = _as_series(R_obs, "R_obs")
    if I_obs.size != R_obs.size:
        raise ValueError("I_obs and R_obs must have the same length")
    if N <= 0:
        raise ValueError("N must be positive")
    n = I_obs.size
    times = np.arange(n, dtype=float)
    I0 = max(I_obs[0], 1.0)
    R0 = max(R_obs[0], 0.0)
    scale_I = max(float(np.max(I_obs)), 1.0)
    scale_R = max(float(np.max(R_obs)), 1.0)

    def residuals(p):
        pred = simulate_sir(p[0], p[1], N, I0, R0, times)
        if pred is None:
            return np.full(2 * n, 1e3)
        return np.concatenate([(pred[:, 1] - I_obs) / scale_I,
                               (pred[:, 2] - R_obs) / scale_R])

    result = least_squares(residuals, x0=np.asarray(initial_guess, dtype=float),
                           bounds=([RATE_LOWER, RATE_LOWER], [RATE_UPPER, RATE_UPPER]),
                           method="trf")
    beta, gamma = result.x
    cov = _covariance(result)
    se = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    grad = np.array([1.0 / gamma, -beta / gamma ** 2])
    r0_value = beta / gamma
    r0_se = float(np.sqrt(max(grad @ cov @ grad, 0.0)))
    pred = simulate_sir(beta, gamma, N, I0, R0, times)
    metrics_I = _fit_metrics(I_obs, pred[:, 1])
    metrics_R = _fit_metrics(R_obs, pred[:, 2])
    logger.info("SIR fit: beta=%.5f gamma=%.5f R0=%.3f", beta, gamma, r0_value)
    return {
        "beta": float(beta), "beta_se": float(se[0]),
        "gamma": float(gamma), "gamma_se": float(se[1]),
        "R0": float(r0_value), "R0_se": r0_se,
        "relative_error_beta": float(se[0] / beta) if beta else float("nan"),
        "relative_error_gamma": float(se[1] / gamma) if gamma else float("nan"),
        "success": bool(result.success),
        "fit_I": metrics_I, "fit_R": metrics_R,
        "pred_I": pred[:, 1], "pred_R": pred[:, 2],
    }


def fit_seir(E_obs, I_obs, R_obs, N, initial_guess=(0.3, 0.1, 0.05)):
    """Fit beta, sigma and gamma of the SEIR model to exposed, infectious and recovered counts.

    beta is the effective transmission rate (beta*r of the simulation model).
    Returns a dict with parameter values, standard errors, R0 = beta/gamma, metrics and
    predicted arrays pred_E, pred_I, pred_R.
    """
    E_obs = _as_series(E_obs, "E_obs")
    I_obs = _as_series(I_obs, "I_obs")
    R_obs = _as_series(R_obs, "R_obs")
    if not (E_obs.size == I_obs.size == R_obs.size):
        raise ValueError("E_obs, I_obs and R_obs must have the same length")
    if N <= 0:
        raise ValueError("N must be positive")
    n = E_obs.size
    times = np.arange(n, dtype=float)
    E0 = max(E_obs[0], 0.0)
    I0 = max(I_obs[0], 1.0)
    R0 = max(R_obs[0], 0.0)
    scale_E = max(float(np.max(E_obs)), 1.0)
    scale_I = max(float(np.max(I_obs)), 1.0)
    scale_R = max(float(np.max(R_obs)), 1.0)

    def residuals(p):
        pred = simulate_seir(p[0], p[1], p[2], N, E0, I0, R0, times)
        if pred is None:
            return np.full(3 * n, 1e3)
        return np.concatenate([(pred[:, 1] - E_obs) / scale_E,
                               (pred[:, 2] - I_obs) / scale_I,
                               (pred[:, 3] - R_obs) / scale_R])

    result = least_squares(
        residuals, x0=np.asarray(initial_guess, dtype=float),
        bounds=([RATE_LOWER] * 3, [RATE_UPPER] * 3), method="trf")
    beta, sigma, gamma = result.x
    cov = _covariance(result)
    se = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    grad = np.array([1.0 / gamma, 0.0, -beta / gamma ** 2])
    r0_value = beta / gamma
    r0_se = float(np.sqrt(max(grad @ cov @ grad, 0.0)))
    pred = simulate_seir(beta, sigma, gamma, N, E0, I0, R0, times)
    logger.info("SEIR fit: beta=%.5f sigma=%.5f gamma=%.5f R0=%.3f",
                beta, sigma, gamma, r0_value)
    return {
        "beta": float(beta), "beta_se": float(se[0]),
        "sigma": float(sigma), "sigma_se": float(se[1]),
        "gamma": float(gamma), "gamma_se": float(se[2]),
        "R0": float(r0_value), "R0_se": r0_se,
        "relative_error_beta": float(se[0] / beta) if beta else float("nan"),
        "relative_error_sigma": float(se[1] / sigma) if sigma else float("nan"),
        "relative_error_gamma": float(se[2] / gamma) if gamma else float("nan"),
        "success": bool(result.success),
        "fit_I": _fit_metrics(I_obs, pred[:, 2]),
        "pred_E": pred[:, 1], "pred_I": pred[:, 2], "pred_R": pred[:, 3],
    }


def estimate_parameters(daily, N):
    """Fit both SIR and SEIR models to the processed daily S/E/I/R series."""
    sir = fit_sir(daily["I"], daily["R"], N)
    seir = fit_seir(daily["E"], daily["I"], daily["R"], N)
    return {"sir": sir, "seir": seir}


def write_estimation_report(path, estimation, data_info):
    """Write fitted parameters, standard errors, relative errors and fit quality."""
    import os
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    sir = estimation["sir"]
    seir = estimation["seir"]
    lines = [
        "Parameter estimation results",
        "=" * 60,
        f"Data: {data_info.get('days', 'n/a')} daily observations, "
        f"population N = {data_info.get('population', 'n/a')}",
        "",
        "SIR model",
        f"  beta  = {sir['beta']:.6f}  (std. error {sir['beta_se']:.6f}, "
        f"relative error {sir['relative_error_beta']:.4f})",
        f"  gamma = {sir['gamma']:.6f}  (std. error {sir['gamma_se']:.6f}, "
        f"relative error {sir['relative_error_gamma']:.4f})",
        f"  R0    = {sir['R0']:.4f}  (std. error {sir['R0_se']:.4f})",
        f"  Infectious-curve fit: MSE={sir['fit_I']['MSE']:.4f}, "
        f"RMSE={sir['fit_I']['RMSE']:.4f}, MAE={sir['fit_I']['MAE']:.4f}",
        f"  Optimizer converged: {sir['success']}",
        "",
        "SEIR model (beta is the effective transmission rate)",
        f"  beta  = {seir['beta']:.6f}  (std. error {seir['beta_se']:.6f}, "
        f"relative error {seir['relative_error_beta']:.4f})",
        f"  sigma = {seir['sigma']:.6f}  (std. error {seir['sigma_se']:.6f}, "
        f"relative error {seir['relative_error_sigma']:.4f})",
        f"  gamma = {seir['gamma']:.6f}  (std. error {seir['gamma_se']:.6f}, "
        f"relative error {seir['relative_error_gamma']:.4f})",
        f"  R0    = {seir['R0']:.4f}  (std. error {seir['R0_se']:.4f})",
        f"  Infectious-curve fit: MSE={seir['fit_I']['MSE']:.4f}, "
        f"RMSE={seir['fit_I']['RMSE']:.4f}, MAE={seir['fit_I']['MAE']:.4f}",
        f"  Optimizer converged: {seir['success']}",
    ]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("Parameter estimation report written to %s", path)
    return path
