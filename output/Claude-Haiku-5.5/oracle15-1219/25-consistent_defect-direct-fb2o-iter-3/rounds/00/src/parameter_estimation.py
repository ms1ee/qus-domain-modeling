"""Parameter estimation for SIR and SEIR models fitted to observed data."""

import logging

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares

from utils import write_lines

logger = logging.getLogger(__name__)

BOUNDS_MAX = 5.0


def _sir_rhs(y, t, beta, gamma, N):
    S, I, R = y
    inf = beta * S * I / N
    return [-inf, inf - gamma * I, gamma * I]


def _seir_rhs(y, t, beta, sigma, gamma, N):
    S, E, I, R = y
    inf = beta * S * I / N
    return [-inf, inf - sigma * E, sigma * E - gamma * I, gamma * I]


def _standard_errors(result):
    """Approximate standard errors from the Jacobian at the solution."""
    jac = result.jac
    dof = max(1, result.fun.size - jac.shape[1])
    s2 = 2.0 * result.cost / dof
    cov = np.linalg.pinv(jac.T @ jac) * s2
    return np.sqrt(np.clip(np.diag(cov), 0.0, None))


def _rmse(a, b):
    return float(np.sqrt(np.mean((np.asarray(a) - np.asarray(b)) ** 2)))


def fit_sir(I_obs, R_obs, N):
    """Fit beta and gamma of the SIR model to observed I and R series.

    Returns a dictionary of estimates, standard errors and fit metrics, or
    None if the optimisation fails.
    """
    I_obs = np.asarray(I_obs, dtype=float)
    R_obs = np.asarray(R_obs, dtype=float)
    if I_obs.size < 3 or I_obs.size != R_obs.size:
        raise ValueError("fit_sir needs at least 3 observations and equal-length I/R series")
    t = np.arange(I_obs.size, dtype=float)
    y0 = [N - I_obs[0] - R_obs[0], I_obs[0], R_obs[0]]

    def residuals(p):
        sol = odeint(_sir_rhs, y0, t, args=(p[0], p[1], N))
        return np.concatenate([sol[:, 1] - I_obs, sol[:, 2] - R_obs])

    try:
        res = least_squares(residuals, x0=[0.2, 0.1], bounds=([0.0, 0.0], [BOUNDS_MAX, BOUNDS_MAX]))
    except (RuntimeError, ValueError, np.linalg.LinAlgError) as exc:
        logger.error("SIR parameter estimation failed: %s", exc)
        return None
    se = _standard_errors(res)
    beta, gamma = res.x
    sol = odeint(_sir_rhs, y0, t, args=(beta, gamma, N))
    return {
        "beta": float(beta), "gamma": float(gamma),
        "beta_se": float(se[0]), "gamma_se": float(se[1]),
        "R0": float(beta / gamma) if gamma > 0 else float("inf"),
        "rmse_I": _rmse(sol[:, 1], I_obs), "rmse_R": _rmse(sol[:, 2], R_obs),
        "converged": bool(res.success), "n_obs": int(I_obs.size),
    }


def fit_seir(I_obs, R_obs, N, E0):
    """Fit beta, sigma and gamma of the SEIR model to observed I and R series.

    The exposed compartment is not observed; its initial value E0 is supplied.
    Returns a dictionary or None if the optimisation fails.
    """
    I_obs = np.asarray(I_obs, dtype=float)
    R_obs = np.asarray(R_obs, dtype=float)
    if I_obs.size < 3 or I_obs.size != R_obs.size:
        raise ValueError("fit_seir needs at least 3 observations and equal-length I/R series")
    t = np.arange(I_obs.size, dtype=float)
    y0 = [N - E0 - I_obs[0] - R_obs[0], E0, I_obs[0], R_obs[0]]

    def residuals(p):
        sol = odeint(_seir_rhs, y0, t, args=(p[0], p[1], p[2], N))
        return np.concatenate([sol[:, 2] - I_obs, sol[:, 3] - R_obs])

    try:
        res = least_squares(residuals, x0=[0.3, 0.2, 0.1],
                            bounds=([0.0, 0.0, 0.0], [BOUNDS_MAX] * 3))
    except (RuntimeError, ValueError, np.linalg.LinAlgError) as exc:
        logger.error("SEIR parameter estimation failed: %s", exc)
        return None
    se = _standard_errors(res)
    beta, sigma, gamma = res.x
    sol = odeint(_seir_rhs, y0, t, args=(beta, sigma, gamma, N))
    return {
        "beta": float(beta), "sigma": float(sigma), "gamma": float(gamma),
        "beta_se": float(se[0]), "sigma_se": float(se[1]), "gamma_se": float(se[2]),
        "R0": float(beta / gamma) if gamma > 0 else float("inf"),
        "rmse_I": _rmse(sol[:, 2], I_obs), "rmse_R": _rmse(sol[:, 3], R_obs),
        "converged": bool(res.success), "n_obs": int(I_obs.size),
    }


def write_parameter_estimation(path, sir_fit, seir_fit, N):
    """Write fitted parameters, standard errors and fit errors to a text file."""
    lines = ["Parameter estimation results (fitted to Hubei COVID-19 data)",
             f"Population N = {N}", ""]
    if sir_fit is None:
        lines.append("SIR: estimation failed")
    else:
        lines += [
            "SIR model",
            f"  beta  = {sir_fit['beta']:.6f} +/- {sir_fit['beta_se']:.6f}",
            f"  gamma = {sir_fit['gamma']:.6f} +/- {sir_fit['gamma_se']:.6f}",
            f"  R0 = beta/gamma = {sir_fit['R0']:.4f}",
            f"  RMSE (I) = {sir_fit['rmse_I']:.4f}",
            f"  RMSE (R) = {sir_fit['rmse_R']:.4f}",
            f"  converged = {sir_fit['converged']}",
        ]
    lines.append("")
    if seir_fit is None:
        lines.append("SEIR: estimation failed")
    else:
        lines += [
            "SEIR model (E not observed; initial E from preprocessing)",
            f"  beta  = {seir_fit['beta']:.6f} +/- {seir_fit['beta_se']:.6f}",
            f"  sigma = {seir_fit['sigma']:.6f} +/- {seir_fit['sigma_se']:.6f}",
            f"  gamma = {seir_fit['gamma']:.6f} +/- {seir_fit['gamma_se']:.6f}",
            f"  R0 = beta/gamma = {seir_fit['R0']:.4f}",
            f"  RMSE (I) = {seir_fit['rmse_I']:.4f}",
            f"  RMSE (R) = {seir_fit['rmse_R']:.4f}",
            f"  converged = {seir_fit['converged']}",
        ]
    return write_lines(path, lines)
