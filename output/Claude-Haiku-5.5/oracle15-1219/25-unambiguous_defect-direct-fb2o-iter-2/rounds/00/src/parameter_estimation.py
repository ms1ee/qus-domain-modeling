"""Parameter estimation for SI, SIR and SEIR models using nonlinear least squares."""

import logging

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

from models.integrators import rk4_integrate
from report import write_lines
from validation import require_positive

logger = logging.getLogger(__name__)

FIT_DT = 0.5          # integration step (days) used inside the fitting loop
PARAM_FLOOR = 1e-6
PARAM_CEIL = 10.0


def _clean_series(values, name):
    """Interpolate missing values and validate that the series is usable."""
    arr = pd.Series(np.asarray(values, dtype=float)).interpolate(
        limit_direction="both"
    ).to_numpy(dtype=float)
    if arr.size < 2:
        raise ValueError(f"{name} needs at least two observations")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contains no usable values")
    return arr


def _error_metrics(observed, predicted):
    """Return (RMSE, MAE) between two equal-length arrays."""
    diff = np.asarray(observed, dtype=float) - np.asarray(predicted, dtype=float)
    return float(np.sqrt(np.mean(diff ** 2))), float(np.mean(np.abs(diff)))


def simulate_si(k, N, I0, days):
    """SI trajectory with k = beta * r. Columns: S, I."""
    def deriv(y):
        s, i = y
        new = k * s * i / N
        return np.array([-new, new])
    return rk4_integrate(deriv, [N - I0, I0], days, FIT_DT)


def simulate_sir(beta, gamma, N, I0, R0, days):
    """SIR trajectory. Columns: S, I, R."""
    def deriv(y):
        s, i, _ = y
        new = beta * s * i / N
        return np.array([-new, new - gamma * i, gamma * i])
    s0 = max(N - I0 - R0, 0.0)
    return rk4_integrate(deriv, [s0, I0, R0], days, FIT_DT)


def simulate_seir(beta, sigma, gamma, N, E0, I0, R0, days):
    """SEIR trajectory. Columns: S, E, I, R."""
    def deriv(y):
        s, e, i, _ = y
        new = beta * s * i / N
        return np.array([-new, new - sigma * e, sigma * e - gamma * i, gamma * i])
    s0 = max(N - E0 - I0 - R0, 0.0)
    return rk4_integrate(deriv, [s0, E0, I0, R0], days, FIT_DT)


def _multi_start_fit(residual, starts, lower, upper):
    """Run least squares from several starting points and keep the best fit."""
    lower = np.asarray(lower, dtype=float)
    upper = np.asarray(upper, dtype=float)
    best = None
    for start in starts:
        x0 = np.clip(np.asarray(start, dtype=float), lower + 1e-9, upper - 1e-9)
        try:
            res = least_squares(residual, x0, bounds=(lower, upper),
                                method="trf", max_nfev=500)
        except (ValueError, FloatingPointError, OverflowError) as exc:
            logger.warning("Estimation from start %s failed: %s", list(start), exc)
            continue
        if not np.isfinite(res.cost):
            continue
        if best is None or res.cost < best.cost:
            best = res
    if best is None:
        raise RuntimeError("parameter estimation failed for every starting point")
    return best


def _standard_errors(res):
    """Approximate standard errors from the Jacobian at the optimum."""
    jac = res.jac
    dof = max(res.fun.size - res.x.size, 1)
    s2 = 2.0 * res.cost / dof
    try:
        cov = np.linalg.pinv(jac.T @ jac) * s2
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        return np.full(res.x.size, np.nan)


def fit_si(I_obs, N):
    """Estimate k = beta * r of the SI model from active infections I(t)."""
    N = require_positive("N", N)
    I = _clean_series(I_obs, "I")
    days = len(I) - 1
    I0 = max(float(I[0]), 1.0)
    scale = max(float(np.max(np.abs(I))), 1.0)

    def residual(p):
        out = simulate_si(p[0], N, I0, days)
        return (out[:, 1] - I) / scale

    res = _multi_start_fit(residual, [[0.05], [0.1], [0.5], [1.0]],
                           [PARAM_FLOOR], [PARAM_CEIL])
    k = float(res.x[0])
    out = simulate_si(k, N, I0, days)
    se = _standard_errors(res)
    rmse, mae = _error_metrics(I, out[:, 1])
    return {
        "model": "SI",
        "beta_times_r": k,
        "beta_times_r_se": float(se[0]),
        "rmse_I": rmse,
        "mae_I": mae,
        "predicted_I": out[:, 1],
    }


def fit_sir(I_obs, R_obs, N):
    """Estimate beta and gamma of the SIR model from I(t) and R(t)."""
    N = require_positive("N", N)
    I = _clean_series(I_obs, "I")
    R = _clean_series(R_obs, "R")
    if len(I) != len(R):
        raise ValueError("I and R series must have the same length")
    days = len(I) - 1
    I0 = max(float(I[0]), 1.0)
    R0 = max(float(R[0]), 0.0)
    scale_i = max(float(np.max(np.abs(I))), 1.0)
    scale_r = max(float(np.max(np.abs(R))), 1.0)

    def residual(p):
        out = simulate_sir(p[0], p[1], N, I0, R0, days)
        return np.concatenate([(out[:, 1] - I) / scale_i, (out[:, 2] - R) / scale_r])

    starts = [[0.1, 0.05], [0.3, 0.1], [0.5, 0.2], [1.0, 0.3], [0.05, 0.02]]
    res = _multi_start_fit(residual, starts, [PARAM_FLOOR] * 2, [PARAM_CEIL] * 2)
    beta, gamma = float(res.x[0]), float(res.x[1])
    out = simulate_sir(beta, gamma, N, I0, R0, days)
    se = _standard_errors(res)
    rmse, mae = _error_metrics(I, out[:, 1])
    return {
        "model": "SIR",
        "beta": beta,
        "beta_se": float(se[0]),
        "gamma": gamma,
        "gamma_se": float(se[1]),
        "R0_basic": beta / gamma,
        "rmse_I": rmse,
        "mae_I": mae,
        "predicted_I": out[:, 2 - 1],
    }


def fit_seir(E_obs, I_obs, R_obs, N):
    """Estimate beta, sigma and gamma of the SEIR model from E(t), I(t), R(t)."""
    N = require_positive("N", N)
    E = _clean_series(E_obs, "E")
    I = _clean_series(I_obs, "I")
    R = _clean_series(R_obs, "R")
    if not (len(E) == len(I) == len(R)):
        raise ValueError("E, I and R series must have the same length")
    days = len(I) - 1
    E0 = max(float(E[0]), 0.0)
    I0 = max(float(I[0]), 1.0)
    R0 = max(float(R[0]), 0.0)
    scale_e = max(float(np.max(np.abs(E))), 1.0)
    scale_i = max(float(np.max(np.abs(I))), 1.0)
    scale_r = max(float(np.max(np.abs(R))), 1.0)

    def residual(p):
        out = simulate_seir(p[0], p[1], p[2], N, E0, I0, R0, days)
        return np.concatenate([
            (out[:, 1] - E) / scale_e,
            (out[:, 2] - I) / scale_i,
            (out[:, 3] - R) / scale_r,
        ])

    starts = [[0.5, 0.2, 0.1], [0.2, 0.1, 0.05], [1.0, 0.5, 0.2], [0.3, 0.1, 0.1]]
    res = _multi_start_fit(residual, starts, [PARAM_FLOOR] * 3, [PARAM_CEIL] * 3)
    beta, sigma, gamma = (float(v) for v in res.x)
    out = simulate_seir(beta, sigma, gamma, N, E0, I0, R0, days)
    se = _standard_errors(res)
    rmse, mae = _error_metrics(I, out[:, 2])
    return {
        "model": "SEIR",
        "beta": beta,
        "beta_se": float(se[0]),
        "sigma": sigma,
        "sigma_se": float(se[1]),
        "gamma": gamma,
        "gamma_se": float(se[2]),
        "R0_basic": beta / gamma,
        "rmse_I": rmse,
        "mae_I": mae,
        "predicted_I": out[:, 2],
    }


def write_parameter_report(path, results):
    """Write fitted parameters, standard errors and fit errors to a text file."""
    lines = [
        "Parameter estimation results (Hubei Province COVID-19 data)",
        "Method: nonlinear least squares (scipy.optimize.least_squares, TRF),",
        "multi-start; standard errors from the Jacobian at the optimum.",
        "=" * 70,
    ]
    for name in ("SI", "SIR", "SEIR"):
        result = results.get(name)
        lines.append("")
        if not result:
            lines.append(f"[{name}] not estimated (see log for details)")
            continue
        lines.append(f"[{name}]")
        for key, value in result.items():
            if key == "predicted_I" or key == "model":
                continue
            if isinstance(value, float):
                lines.append(f"{key} = {value:.6g}")
            else:
                lines.append(f"{key} = {value}")
        if name in ("SIR", "SEIR"):
            lines.append(
                "relative_error_beta_percent = "
                f"{_relative_error(result, 'beta'):.4g}"
            )
    return write_lines(path, lines)


def _relative_error(result, key):
    """Standard error divided by the estimate, in percent."""
    value = result.get(key, 0.0)
    se = result.get(f"{key}_se", np.nan)
    if not value:
        return float("nan")
    return float(100.0 * se / abs(value))
