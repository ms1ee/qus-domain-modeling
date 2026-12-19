"""Parameter estimation for SIR and SEIR models fitted to observed compartments."""

import logging
import os

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

logger = logging.getLogger(__name__)

SIR_STARTS = [(0.05, 0.02), (0.3, 0.1), (1.0, 0.3)]
SEIR_STARTS = [(0.3, 0.2, 0.1), (1.0, 0.5, 0.2), (0.1, 0.1, 0.05)]


def _as_array(values):
    return np.asarray(values, dtype=float).ravel()


def _integrate(rhs, y0, t_eval):
    """Integrate an ODE and return the state trajectory (rows = compartments)."""
    sol = solve_ivp(
        rhs, (t_eval[0], t_eval[-1]), y0, t_eval=t_eval, method="LSODA",
        rtol=1e-6, atol=1e-6,
    )
    if not sol.success or sol.y.shape[1] != len(t_eval):
        return None
    return np.maximum(sol.y, 0.0)


def simulate_sir_trajectory(beta, gamma, y0, t_eval):
    """Simulate SIR; returns array (3, len(t_eval)) of S, I, R or None on failure."""
    N = float(sum(y0))

    def rhs(_t, y):
        S, I, _R = y
        inf = beta * S * I / N
        return [-inf, inf - gamma * I, gamma * I]

    return _integrate(rhs, list(y0), np.asarray(t_eval, dtype=float))


def simulate_seir_trajectory(beta_r, sigma, gamma, y0, t_eval):
    """Simulate SEIR with transmission beta_r = beta*r; returns (4, n) or None."""
    N = float(sum(y0))

    def rhs(_t, y):
        S, E, I, _R = y
        inf = beta_r * S * I / N
        return [-inf, inf - sigma * E, sigma * E - gamma * I, gamma * I]

    return _integrate(rhs, list(y0), np.asarray(t_eval, dtype=float))


def _multi_start_fit(residuals, starts, lower, upper):
    """Least-squares fit from several starting points; returns the best result."""
    best = None
    for x0 in starts:
        try:
            res = least_squares(
                residuals, np.asarray(x0, dtype=float), bounds=(lower, upper),
                method="trf", xtol=1e-10, ftol=1e-10, gtol=1e-10, max_nfev=2000,
            )
        except (ValueError, FloatingPointError) as exc:
            logger.warning("Fit from start %s failed: %s", x0, exc)
            continue
        if best is None or res.cost < best.cost:
            best = res
    if best is None:
        raise RuntimeError("Parameter estimation failed for all starting points")
    return best


def _standard_errors(jac, residuals):
    """Asymptotic standard errors from the Jacobian and residuals."""
    n_par = jac.shape[1]
    dof = max(residuals.size - n_par, 1)
    sigma2 = float(np.sum(residuals ** 2)) / dof
    try:
        cov = np.linalg.pinv(jac.T @ jac) * sigma2
        return np.sqrt(np.abs(np.diag(cov)))
    except np.linalg.LinAlgError:
        return np.full(n_par, np.nan)


def _error_stats(observed, predicted):
    """Return (RMSE, MAE) between two arrays."""
    diff = np.asarray(predicted, float) - np.asarray(observed, float)
    return float(np.sqrt(np.mean(diff ** 2))), float(np.mean(np.abs(diff)))


def fit_sir(S_obs, I_obs, R_obs):
    """Fit beta and gamma of the SIR model to observed S, I, R (daily values).

    Returns:
        dict with fitted parameters, standard errors, R0, error metrics and the
        fitted trajectory.
    """
    S, I, R = _as_array(S_obs), _as_array(I_obs), _as_array(R_obs)
    n = min(len(S), len(I), len(R))
    if n < 3:
        raise ValueError("At least three observations are needed to fit the SIR model")
    S, I, R = S[:n], I[:n], R[:n]
    t = np.arange(n, dtype=float)
    y0 = [S[0], I[0], R[0]]
    scale_i = max(float(np.max(np.abs(I))), 1.0)
    scale_r = max(float(np.max(np.abs(R))), 1.0)

    def residuals(p):
        traj = simulate_sir_trajectory(p[0], p[1], y0, t)
        if traj is None:
            return np.full(2 * n, 1e3)
        return np.concatenate([(traj[1] - I) / scale_i, (traj[2] - R) / scale_r])

    best = _multi_start_fit(residuals, SIR_STARTS, [1e-6, 1e-6], [5.0, 5.0])
    beta, gamma = (float(v) for v in best.x)
    traj = simulate_sir_trajectory(beta, gamma, y0, t)
    if traj is None:
        traj = np.full((3, n), np.nan)
    se = _standard_errors(best.jac, best.fun)
    rmse_i, mae_i = _error_stats(I, traj[1])
    rmse_r, mae_r = _error_stats(R, traj[2])
    return {
        "beta": beta,
        "gamma": gamma,
        "beta_se": float(se[0]),
        "gamma_se": float(se[1]),
        "R0": beta / gamma if gamma > 0 else float("inf"),
        "RMSE_I": rmse_i,
        "MAE_I": mae_i,
        "RMSE_R": rmse_r,
        "MAE_R": mae_r,
        "success": bool(best.success),
        "cost": float(best.cost),
        "fitted": {"S": traj[0], "I": traj[1], "R": traj[2]},
        "t": t,
    }


def fit_seir(S_obs, E_obs, I_obs, R_obs):
    """Fit beta*r, sigma and gamma of the SEIR model to observed E, I, R.

    Returns:
        dict with fitted parameters (beta_times_r, sigma, gamma), standard
        errors, R0 = beta*r/gamma, error metrics and the fitted trajectory.
    """
    S, E = _as_array(S_obs), _as_array(E_obs)
    I, R = _as_array(I_obs), _as_array(R_obs)
    n = min(len(S), len(E), len(I), len(R))
    if n < 3:
        raise ValueError("At least three observations are needed to fit the SEIR model")
    S, E, I, R = S[:n], E[:n], I[:n], R[:n]
    t = np.arange(n, dtype=float)
    y0 = [S[0], E[0], I[0], R[0]]
    scale_e = max(float(np.max(np.abs(E))), 1.0)
    scale_i = max(float(np.max(np.abs(I))), 1.0)
    scale_r = max(float(np.max(np.abs(R))), 1.0)

    def residuals(p):
        traj = simulate_seir_trajectory(p[0], p[1], p[2], y0, t)
        if traj is None:
            return np.full(3 * n, 1e3)
        return np.concatenate([
            (traj[1] - E) / scale_e,
            (traj[2] - I) / scale_i,
            (traj[3] - R) / scale_r,
        ])

    best = _multi_start_fit(
        residuals, SEIR_STARTS, [1e-6, 1e-3, 1e-3], [10.0, 5.0, 5.0]
    )
    beta_r, sigma, gamma = (float(v) for v in best.x)
    traj = simulate_seir_trajectory(beta_r, sigma, gamma, y0, t)
    if traj is None:
        traj = np.full((4, n), np.nan)
    se = _standard_errors(best.jac, best.fun)
    rmse_i, mae_i = _error_stats(I, traj[2])
    rmse_r, mae_r = _error_stats(R, traj[3])
    return {
        "beta_times_r": beta_r,
        "sigma": sigma,
        "gamma": gamma,
        "beta_times_r_se": float(se[0]),
        "sigma_se": float(se[1]),
        "gamma_se": float(se[2]),
        "R0": beta_r / gamma if gamma > 0 else float("inf"),
        "RMSE_I": rmse_i,
        "MAE_I": mae_i,
        "RMSE_R": rmse_r,
        "MAE_R": mae_r,
        "success": bool(best.success),
        "cost": float(best.cost),
        "fitted": {"S": traj[0], "E": traj[1], "I": traj[2], "R": traj[3]},
        "t": t,
    }


def _fmt(value):
    """Format a number for reports (handles inf/nan)."""
    if value is None:
        return "n/a"
    if np.isinf(value):
        return "inf"
    if np.isnan(value):
        return "nan"
    return f"{value:.6g}"


def _rel_error(value, se):
    """Relative standard error in percent."""
    if value == 0 or np.isnan(se):
        return float("nan")
    return 100.0 * abs(se / value)


def write_estimation_report(path, sir_fit, seir_fit, info):
    """Write the parameter estimation results to a text file.

    Args:
        path: output file path.
        sir_fit, seir_fit: dicts returned by fit_sir / fit_seir.
        info: dict with "rows", "mapping", "mapping_accuracy", "issues".

    Returns:
        the report text.
    """
    lines = [
        "PARAMETER ESTIMATION RESULTS",
        "============================",
        f"Observations used: {info.get('rows', 'n/a')} days",
        f"Column mapping accuracy: {info.get('mapping_accuracy', 0.0):.1f}%",
        f"Column mapping: {info.get('mapping', {})}",
        f"Integrity issues: {info.get('issues') or 'none'}",
        "",
        "SIR model (fitted to I and R)",
        "-----------------------------",
        f"beta  = {_fmt(sir_fit['beta'])}  (SE {_fmt(sir_fit['beta_se'])}, "
        f"relative {_fmt(_rel_error(sir_fit['beta'], sir_fit['beta_se']))}%)",
        f"gamma = {_fmt(sir_fit['gamma'])}  (SE {_fmt(sir_fit['gamma_se'])}, "
        f"relative {_fmt(_rel_error(sir_fit['gamma'], sir_fit['gamma_se']))}%)",
        f"R0 = beta/gamma = {_fmt(sir_fit['R0'])}",
        f"RMSE(I) = {_fmt(sir_fit['RMSE_I'])}, MAE(I) = {_fmt(sir_fit['MAE_I'])}",
        f"RMSE(R) = {_fmt(sir_fit['RMSE_R'])}, MAE(R) = {_fmt(sir_fit['MAE_R'])}",
        f"Optimizer success: {sir_fit['success']}, cost = {_fmt(sir_fit['cost'])}",
        "",
        "SEIR model (fitted to E, I and R)",
        "---------------------------------",
        f"beta*r = {_fmt(seir_fit['beta_times_r'])}  (SE {_fmt(seir_fit['beta_times_r_se'])})",
        f"sigma  = {_fmt(seir_fit['sigma'])}  (SE {_fmt(seir_fit['sigma_se'])})",
        f"gamma  = {_fmt(seir_fit['gamma'])}  (SE {_fmt(seir_fit['gamma_se'])})",
        f"R0 = beta*r/gamma = {_fmt(seir_fit['R0'])}",
        f"RMSE(I) = {_fmt(seir_fit['RMSE_I'])}, MAE(I) = {_fmt(seir_fit['MAE_I'])}",
        f"RMSE(R) = {_fmt(seir_fit['RMSE_R'])}, MAE(R) = {_fmt(seir_fit['MAE_R'])}",
        f"Optimizer success: {seir_fit['success']}, cost = {_fmt(seir_fit['cost'])}",
        "",
    ]
    text = "\n".join(lines)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return text
