"""Parameter estimation for the SIR and SEIR models fitted to processed real data.

Parameters are optimised in log-space (guaranteeing positivity) with
scipy.optimize.least_squares from several starting points; the best fit is kept.
Standard errors come from the Gauss-Newton covariance estimate, transformed to
the original scale with the delta method.
"""

import logging

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

from validation import check_series, require_positive

logger = logging.getLogger(__name__)

SIR_STARTS = [(0.3, 0.1), (0.5, 0.2), (1.0, 0.1), (0.1, 0.05)]
SEIR_STARTS = [(0.3, 0.2, 0.1), (0.5, 0.1, 0.2), (1.0, 0.3, 0.1)]


def _rhs(kind, params, N):
    """Build the ODE right-hand side for the requested model."""
    if kind == "SIR":
        beta, gamma = params

        def rhs(_t, y):
            S, I, _R = y
            new = beta * S * I / N
            return [-new, new - gamma * I, gamma * I]
    else:
        beta, sigma, gamma = params

        def rhs(_t, y):
            S, E, I, _R = y
            new = beta * S * I / N
            return [-new, new - sigma * E, sigma * E - gamma * I, gamma * I]
    return rhs


def _simulate(kind, params, t, y0, N):
    """Integrate the model on times ``t``; return None if integration fails."""
    try:
        sol = solve_ivp(_rhs(kind, params, N), (t[0], t[-1]), y0, t_eval=t,
                        method="LSODA", rtol=1e-6, atol=1e-3)
    except Exception:  # solver failures are treated as infeasible parameters
        return None
    if not sol.success or sol.y.shape[1] != len(t):
        return None
    return sol.y


def _fit(kind, t, I_obs, R_obs, y0, N, starts):
    """Multi-start least-squares fit in log-parameter space; returns the best result."""
    n = len(t)
    idx_i, idx_r = (1, 2) if kind == "SIR" else (2, 3)
    scale_i = max(float(np.max(np.abs(I_obs))), 1.0)
    scale_r = max(float(np.max(np.abs(R_obs))), 1.0)
    penalty = np.full(2 * n, 1e3)

    def residuals(theta):
        y = _simulate(kind, np.exp(theta), t, y0, N)
        if y is None:
            return penalty
        return np.concatenate([(y[idx_i] - I_obs) / scale_i,
                               (y[idx_r] - R_obs) / scale_r])

    best = None
    for start in starts:
        try:
            res = least_squares(residuals, np.log(np.asarray(start, dtype=float)),
                                method="trf", max_nfev=400)
        except Exception as exc:  # a failed start should not stop the others
            logger.warning("%s fit from start %s failed: %s", kind, start, exc)
            continue
        if best is None or res.cost < best.cost:
            best = res
    if best is None:
        raise RuntimeError(f"all {kind} fitting starts failed")
    return best


def _log_standard_errors(res, n_obs):
    """Standard errors of the log-parameters from the Gauss-Newton approximation."""
    p = len(res.x)
    dof = max(n_obs - p, 1)
    sigma2 = 2.0 * res.cost / dof
    try:
        cov = sigma2 * np.linalg.pinv(res.jac.T @ res.jac)
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        return np.full(p, np.nan)


def _estimate(kind, series, population, starts):
    """Fit ``kind`` ('SIR' or 'SEIR') to the observed I and R series."""
    N = require_positive("population", population)
    if len(series) < 5:
        raise ValueError("at least 5 observations are required for parameter estimation")
    t = np.arange(len(series), dtype=float)
    I_obs = check_series("I", series["I"].to_numpy(dtype=float))
    R_obs = check_series("R", series["R"].to_numpy(dtype=float))
    E_obs = check_series("E", series["E"].to_numpy(dtype=float))
    I0 = max(I_obs[0], 1.0)
    R0 = max(R_obs[0], 0.0)
    E0 = max(E_obs[0], 0.0)
    if kind == "SIR":
        y0 = [N - I0 - R0, I0, R0]
        names = ["beta", "gamma"]
        idx_i, idx_r = 1, 2
    else:
        y0 = [N - E0 - I0 - R0, E0, I0, R0]
        names = ["beta", "sigma", "gamma"]
        idx_i, idx_r = 2, 3

    best = _fit(kind, t, I_obs, R_obs, y0, N, starts)
    params = np.exp(best.x)
    se = params * _log_standard_errors(best, 2 * len(t))
    trajectory = _simulate(kind, params, t, y0, N)
    if trajectory is None:
        raise RuntimeError(f"{kind} integration failed at the fitted parameters")
    fitted_i = trajectory[idx_i]
    fitted_r = trajectory[idx_r]
    return {
        "model": kind,
        "parameters": [{"parameterName": name, "value": float(v), "error": float(e)}
                       for name, v, e in zip(names, params, se)],
        "derived": {"basicReproductionNumber": float(params[0] / params[-1])},
        "time": t,
        "fitted": {"I": fitted_i, "R": fitted_r},
        "observed": {"I": I_obs, "R": R_obs},
        "rmse_I": float(np.sqrt(np.mean((fitted_i - I_obs) ** 2))),
        "rmse_R": float(np.sqrt(np.mean((fitted_r - R_obs) ** 2))),
        "success": bool(best.success),
        "cost": float(best.cost),
    }


def estimate_sir(series, population, starts=None):
    """Estimate beta and gamma of the SIR model from the processed series."""
    return _estimate("SIR", series, population, starts or SIR_STARTS)


def estimate_seir(series, population, starts=None):
    """Estimate beta_eff, sigma and gamma of the SEIR model (beta_eff includes contacts)."""
    return _estimate("SEIR", series, population, starts or SEIR_STARTS)


def write_parameter_estimation(path, estimates):
    """Write fitted values, errors and fit statistics to a text file."""
    from pathlib import Path

    lines = [
        "Parameter estimation results",
        "Data: Hubei Province COVID-19 processed daily series (I and R fitted jointly).",
        "Method: scipy least_squares (trf) on log-parameters, multi-start;",
        "        errors from the Gauss-Newton covariance (delta method).",
        "",
    ]
    for est in estimates:
        lines.append(f"Model: {est['model']}")
        lines.append(f"{'Parameter':<12}{'Value':>18}{'Error':>18}{'RelErr(%)':>12}")
        for p in est["parameters"]:
            rel = 100.0 * p["error"] / p["value"] if p["value"] else float("nan")
            lines.append(f"{p['parameterName']:<12}{p['value']:>18.6g}"
                         f"{p['error']:>18.6g}{rel:>12.2f}")
        r0 = est["derived"]["basicReproductionNumber"]
        lines.append(f"Derived basic reproduction number R0 = {r0:.4f}")
        lines.append(f"RMSE (I) = {est['rmse_I']:.2f}, RMSE (R) = {est['rmse_R']:.2f}")
        lines.append(f"Converged = {est['success']}, cost = {est['cost']:.6g}")
        lines.append("")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines), encoding="utf-8")
    return str(target)
