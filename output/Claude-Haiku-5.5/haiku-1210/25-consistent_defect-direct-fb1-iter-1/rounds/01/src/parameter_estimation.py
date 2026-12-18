"""Parameter estimation for SIR and SEIR models fitted to daily compartments.

Two optimisers are provided: bounded non-linear least squares (trust-region
reflective, with covariance-based standard errors) and Nelder-Mead simplex on
the sum of squared residuals. Residuals are computed on the infectious (I) and
removed (R) compartments. The SEIR contact rate is absorbed into beta
(beta_eff = r * beta, with r = 1).
"""

import numpy as np
from scipy.optimize import least_squares, minimize

from models.base import integrate

METHODS = ("least_squares", "nelder_mead")


def sir_trajectory(beta, gamma, I0, R0, N, days):
    """Integrate the SIR system and return an array (days+1, 3) of S, I, R."""
    S0 = N - I0 - R0

    def deriv(y):
        S, I, R = y
        new = beta * S * I / N
        return np.array([-new, new - gamma * I, gamma * I])

    return integrate(deriv, [S0, I0, R0], days, 1.0)


def seir_trajectory(beta, sigma, gamma, E0, I0, R0, N, days):
    """Integrate the SEIR system and return an array (days+1, 4) of S, E, I, R."""
    S0 = N - E0 - I0 - R0

    def deriv(y):
        S, E, I, R = y
        new = beta * S * I / N
        return np.array([-new, new - sigma * E, sigma * E - gamma * I, gamma * I])

    return integrate(deriv, [S0, E0, I0, R0], days, 1.0)


def _optimize(residual, x0, lower, upper, method):
    """Minimise the residual vector; return (parameters, standard errors, success)."""
    x0 = np.asarray(x0, dtype=float)
    lower = np.asarray(lower, dtype=float)
    upper = np.asarray(upper, dtype=float)
    if method == "least_squares":
        res = least_squares(residual, x0, bounds=(lower, upper))
        x = np.asarray(res.x, dtype=float)
        resid = np.asarray(res.fun, dtype=float)
        jac = np.asarray(res.jac, dtype=float)
        dof = max(resid.size - x.size, 1)
        s2 = float(np.sum(resid ** 2)) / dof
        try:
            cov = np.linalg.pinv(jac.T @ jac) * s2
        except np.linalg.LinAlgError:
            cov = np.full((x.size, x.size), np.nan)
        se = np.sqrt(np.clip(np.diag(cov), 0.0, None))
        return x, se, bool(res.success)
    if method == "nelder_mead":
        res = minimize(lambda p: float(np.sum(residual(p) ** 2)), x0,
                       method="Nelder-Mead", bounds=list(zip(lower, upper)),
                       options={"maxiter": 4000, "xatol": 1e-9, "fatol": 1e-14})
        se = np.full(x0.size, np.nan)
        return np.asarray(res.x, dtype=float), se, bool(res.success)
    raise ValueError("unknown estimation method {!r}; choose from {}".format(method, METHODS))


def _as_series(values, name):
    """Convert input to a 1-D float array and check it has enough points."""
    arr = np.asarray(values, dtype=float).ravel()
    if arr.size < 3:
        raise ValueError("{} must contain at least 3 observations".format(name))
    if not np.all(np.isfinite(arr)):
        raise ValueError("{} contains non-finite values".format(name))
    return arr


def _ratio(numerator, denominator):
    return float("inf") if denominator == 0 else numerator / denominator


def fit_sir(I_obs, R_obs, N, method="least_squares"):
    """Fit beta and gamma of the SIR model to observed I and R series.

    Returns a dict with keys: model, method, params, std_errors, success,
    basic_R0, rmse_I, rmse_R, relative_rmse_I, prediction (S, I, R arrays).
    """
    I_obs = _as_series(I_obs, "I_obs")
    R_obs = _as_series(R_obs, "R_obs")
    if I_obs.size != R_obs.size:
        raise ValueError("I_obs and R_obs must have the same length")
    days = I_obs.size - 1
    I0 = max(float(I_obs[0]), 1.0)
    R0 = max(float(R_obs[0]), 0.0)
    scale = max(float(np.max(I_obs)), float(np.max(R_obs)), 1.0)

    def residual(p):
        traj = sir_trajectory(p[0], p[1], I0, R0, N, days)
        return np.concatenate([traj[1:, 1] - I_obs[1:], traj[1:, 2] - R_obs[1:]]) / scale

    x, se, success = _optimize(residual, [0.2, 0.1], [0.0, 0.0], [10.0, 1.0], method)
    beta, gamma = float(x[0]), float(x[1])
    traj = sir_trajectory(beta, gamma, I0, R0, N, days)
    rmse_I = float(np.sqrt(np.mean((traj[:, 1] - I_obs) ** 2)))
    rmse_R = float(np.sqrt(np.mean((traj[:, 2] - R_obs) ** 2)))
    return {
        "model": "SIR",
        "method": method,
        "params": {"beta": beta, "gamma": gamma},
        "std_errors": {"beta": float(se[0]), "gamma": float(se[1])},
        "success": success,
        "basic_R0": _ratio(beta, gamma),
        "rmse_I": rmse_I,
        "rmse_R": rmse_R,
        "relative_rmse_I": rmse_I / max(float(np.max(I_obs)), 1.0),
        "prediction": {"S": traj[:, 0], "I": traj[:, 1], "R": traj[:, 2]},
    }


def fit_seir(E_obs, I_obs, R_obs, N, method="least_squares"):
    """Fit beta_eff, sigma and gamma of the SEIR model.

    E_obs supplies the initial exposed count; residuals use I and R.
    Returns a dict with the same keys as :func:`fit_sir` but with E in prediction.
    """
    E_obs = _as_series(E_obs, "E_obs")
    I_obs = _as_series(I_obs, "I_obs")
    R_obs = _as_series(R_obs, "R_obs")
    if not (E_obs.size == I_obs.size == R_obs.size):
        raise ValueError("E_obs, I_obs and R_obs must have the same length")
    days = I_obs.size - 1
    E0 = max(float(E_obs[0]), 0.0)
    I0 = max(float(I_obs[0]), 1.0)
    R0 = max(float(R_obs[0]), 0.0)
    scale = max(float(np.max(I_obs)), float(np.max(R_obs)), 1.0)

    def residual(p):
        traj = seir_trajectory(p[0], p[1], p[2], E0, I0, R0, N, days)
        return np.concatenate([traj[1:, 2] - I_obs[1:], traj[1:, 3] - R_obs[1:]]) / scale

    x, se, success = _optimize(residual, [0.3, 0.2, 0.1],
                               [0.0, 0.0, 0.0], [10.0, 1.0, 1.0], method)
    beta, sigma, gamma = float(x[0]), float(x[1]), float(x[2])
    traj = seir_trajectory(beta, sigma, gamma, E0, I0, R0, N, days)
    rmse_I = float(np.sqrt(np.mean((traj[:, 2] - I_obs) ** 2)))
    rmse_R = float(np.sqrt(np.mean((traj[:, 3] - R_obs) ** 2)))
    r0 = _ratio(beta, gamma) if gamma > 0 else float("inf")
    return {
        "model": "SEIR",
        "method": method,
        "params": {"beta": beta, "sigma": sigma, "gamma": gamma},
        "std_errors": {"beta": float(se[0]), "sigma": float(se[1]), "gamma": float(se[2])},
        "success": success,
        "basic_R0": r0,
        "rmse_I": rmse_I,
        "rmse_R": rmse_R,
        "relative_rmse_I": rmse_I / max(float(np.max(I_obs)), 1.0),
        "prediction": {"S": traj[:, 0], "E": traj[:, 1], "I": traj[:, 2], "R": traj[:, 3]},
    }


def write_parameter_estimation(fits, path):
    """Write fitted values, standard errors and fit errors to a text file."""
    lines = ["Parameter estimation results",
             "Data: Hubei Province COVID-19, daily S/E/I/R compartments derived from cumulative counts",
             "Standard errors are covariance-based (least_squares) or NaN (nelder_mead).",
             ""]
    for fit in fits:
        lines.append("Model: {}   Method: {}   Converged: {}".format(
            fit["model"], fit["method"], fit["success"]))
        for name, value in fit["params"].items():
            lines.append("  {} = {:.6g}  (standard error {:.4g})".format(
                name, value, fit["std_errors"][name]))
        lines.append("  basic reproduction number R0 = {:.4g}".format(fit["basic_R0"]))
        lines.append("  RMSE of I = {:.4f}, RMSE of R = {:.4f}".format(
            fit["rmse_I"], fit["rmse_R"]))
        lines.append("  relative RMSE of I (fraction of peak I) = {:.4f}".format(
            fit["relative_rmse_I"]))
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return path
