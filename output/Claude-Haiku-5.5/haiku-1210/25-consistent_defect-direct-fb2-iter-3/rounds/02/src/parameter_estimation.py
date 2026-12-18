"""Parameter estimation for the SIR and SEIR models fitted to observed daily data."""

import logging
import math

import numpy as np
from scipy.optimize import least_squares, minimize

from models.seir_model import SEIRModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

SIR_STARTS = [(0.05, 0.05), (0.3, 0.1), (1.0, 0.2), (2.0, 0.5)]
SIR_LOWER, SIR_UPPER = [0.0, 0.0], [5.0, 5.0]
SEIR_STARTS = [(0.2, 0.1, 0.1), (0.5, 0.2, 0.1), (1.0, 0.5, 0.3), (2.0, 1.0, 0.5)]
SEIR_LOWER, SEIR_UPPER = [0.0, 0.0, 0.0], [5.0, 5.0, 5.0]


def _as_series(values, name):
    arr = np.asarray(values, dtype=float)
    if arr.ndim != 1:
        raise ValueError(f"{name} must be one-dimensional")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contains non-finite values")
    return arr


def _scale(observed):
    """Normalisation factor so that different compartments carry comparable weight."""
    return max(float(np.max(np.abs(observed))), 1.0)


def _rmse(a, b):
    return float(math.sqrt(np.mean((np.asarray(a) - np.asarray(b)) ** 2)))


def _r0(beta, gamma):
    return math.inf if gamma == 0 else beta / gamma


def _fit(residual, starts, lower, upper, method):
    """Multi-start minimisation of the sum of squared residuals."""
    lower = np.asarray(lower, dtype=float)
    upper = np.asarray(upper, dtype=float)
    best = None
    for start in starts:
        x0 = np.clip(np.asarray(start, dtype=float), lower, upper)
        try:
            if method == "nelder-mead":
                sol = minimize(
                    lambda p: float(np.sum(residual(p) ** 2)),
                    x0,
                    method="Nelder-Mead",
                    bounds=list(zip(lower, upper)),
                    options={"maxiter": 4000, "xatol": 1e-8, "fatol": 1e-12},
                )
                candidate = {"x": sol.x, "sse": float(sol.fun), "jac": None,
                             "success": bool(sol.success)}
            elif method == "least_squares":
                sol = least_squares(residual, x0, bounds=(lower, upper),
                                    xtol=1e-10, ftol=1e-10, gtol=1e-10)
                candidate = {"x": sol.x, "sse": float(np.sum(sol.fun ** 2)),
                             "jac": sol.jac, "success": bool(sol.success)}
            else:
                raise ValueError(f"Unknown estimation method '{method}'")
        except (ValueError, FloatingPointError, ArithmeticError) as exc:
            logger.warning("Estimation from start %s failed: %s", start, exc)
            continue
        if best is None or candidate["sse"] < best["sse"]:
            best = candidate
    if best is None:
        raise RuntimeError("Parameter estimation failed for all starting points")
    return best


def _standard_errors(jacobian, sse, n_obs, n_par):
    """Asymptotic standard errors from the Gauss-Newton covariance estimate."""
    if jacobian is None:
        return [float("nan")] * n_par
    dof = max(n_obs - n_par, 1)
    cov = np.linalg.pinv(jacobian.T @ jacobian) * (sse / dof)
    return [float(math.sqrt(v)) if v >= 0 else float("nan") for v in np.diag(cov)]


def _simulate_sir(N, beta, gamma, I0, R0, days):
    return SIRModel({"N": N, "beta": float(beta), "gamma": float(gamma), "I0": float(I0),
                     "R0": float(R0), "days": days, "dt": 1.0}).run_simulation()


def _simulate_seir(N, beta, sigma, gamma, E0, I0, R0, days):
    # r is fixed to 1 so that beta is the effective contact rate beta*r.
    return SEIRModel({"N": N, "beta": float(beta), "sigma": float(sigma),
                      "gamma": float(gamma), "r": 1.0, "E0": float(E0), "I0": float(I0),
                      "R0": float(R0), "days": days, "dt": 1.0}).run_simulation()


def fit_sir(I_obs, R_obs, N, method="least_squares"):
    """Estimate beta and gamma of the SIR model from daily I and R observations."""
    I_obs = _as_series(I_obs, "I_obs")
    R_obs = _as_series(R_obs, "R_obs")
    if I_obs.size != R_obs.size:
        raise ValueError("I_obs and R_obs must have the same length")
    if I_obs.size < 3:
        raise ValueError("At least three observations are required for fitting")
    days = I_obs.size - 1
    scale_i, scale_r = _scale(I_obs), _scale(R_obs)

    def residual(p):
        sim = _simulate_sir(N, p[0], p[1], I_obs[0], R_obs[0], days)
        return np.concatenate([(sim["I"] - I_obs) / scale_i, (sim["R"] - R_obs) / scale_r])

    fit = _fit(residual, SIR_STARTS, SIR_LOWER, SIR_UPPER, method)
    beta, gamma = float(fit["x"][0]), float(fit["x"][1])
    se = _standard_errors(fit["jac"], fit["sse"], 2 * I_obs.size, 2)
    sim = _simulate_sir(N, beta, gamma, I_obs[0], R_obs[0], days)
    return {
        "beta": beta, "gamma": gamma, "se_beta": se[0], "se_gamma": se[1],
        "R0": _r0(beta, gamma), "rmse_I": _rmse(sim["I"], I_obs),
        "rmse_R": _rmse(sim["R"], R_obs), "sse": fit["sse"], "converged": fit["success"],
        "fitted_I": sim["I"], "fitted_R": sim["R"],
    }


def fit_seir(E_obs, I_obs, R_obs, N, method="least_squares"):
    """Estimate effective beta, sigma and gamma of the SEIR model from daily data."""
    E_obs = _as_series(E_obs, "E_obs")
    I_obs = _as_series(I_obs, "I_obs")
    R_obs = _as_series(R_obs, "R_obs")
    if not (E_obs.size == I_obs.size == R_obs.size):
        raise ValueError("E_obs, I_obs and R_obs must have the same length")
    if E_obs.size < 3:
        raise ValueError("At least three observations are required for fitting")
    days = E_obs.size - 1
    scale_e, scale_i, scale_r = _scale(E_obs), _scale(I_obs), _scale(R_obs)

    def residual(p):
        sim = _simulate_seir(N, p[0], p[1], p[2], E_obs[0], I_obs[0], R_obs[0], days)
        return np.concatenate([
            (sim["E"] - E_obs) / scale_e,
            (sim["I"] - I_obs) / scale_i,
            (sim["R"] - R_obs) / scale_r,
        ])

    fit = _fit(residual, SEIR_STARTS, SEIR_LOWER, SEIR_UPPER, method)
    beta, sigma, gamma = (float(v) for v in fit["x"])
    se = _standard_errors(fit["jac"], fit["sse"], 3 * E_obs.size, 3)
    sim = _simulate_seir(N, beta, sigma, gamma, E_obs[0], I_obs[0], R_obs[0], days)
    return {
        "beta": beta, "sigma": sigma, "gamma": gamma,
        "se_beta": se[0], "se_sigma": se[1], "se_gamma": se[2],
        "R0": _r0(beta, gamma), "rmse_E": _rmse(sim["E"], E_obs),
        "rmse_I": _rmse(sim["I"], I_obs), "rmse_R": _rmse(sim["R"], R_obs),
        "sse": fit["sse"], "converged": fit["success"], "fitted_I": sim["I"],
    }


def estimate_all(daily, population, method="least_squares"):
    """Fit both SIR and SEIR models to the daily S/E/I/R table."""
    if method not in ("least_squares", "nelder-mead"):
        raise ValueError(f"Unknown estimation method '{method}'")
    E = daily["E"].to_numpy(float)
    I = daily["I"].to_numpy(float)
    R = daily["R"].to_numpy(float)
    return {
        "sir": fit_sir(I, R, population, method=method),
        "seir": fit_seir(E, I, R, population, method=method),
        "method": method,
        "n_obs": int(len(daily)),
        "population": population,
    }


def _fmt(value):
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "nan"
    if isinstance(value, float) and math.isinf(value):
        return "inf"
    return f"{value:.6g}"


def write_parameter_estimation(est, path):
    """Write fitted values, standard errors and fit errors to a text file."""
    sir, seir = est["sir"], est["seir"]
    lines = [
        "Parameter estimation results (Hubei COVID-19 data)",
        "=" * 60,
        f"Method: {est['method']}",
        f"Population N: {est['population']}",
        f"Number of daily observations: {est['n_obs']}",
        "",
        "[SIR model]",
        f"  beta  = {_fmt(sir['beta'])} +/- {_fmt(sir['se_beta'])} (standard error)",
        f"  gamma = {_fmt(sir['gamma'])} +/- {_fmt(sir['se_gamma'])} (standard error)",
        f"  R0 = beta/gamma = {_fmt(sir['R0'])}",
        f"  RMSE infectious I = {_fmt(sir['rmse_I'])}",
        f"  RMSE removed R    = {_fmt(sir['rmse_R'])}",
        f"  converged = {sir['converged']}",
        "",
        "[SEIR model] (contact rate r fixed at 1; beta is the effective rate beta*r)",
        f"  beta_eff = {_fmt(seir['beta'])} +/- {_fmt(seir['se_beta'])} (standard error)",
        f"  sigma    = {_fmt(seir['sigma'])} +/- {_fmt(seir['se_sigma'])} (standard error)",
        f"  gamma    = {_fmt(seir['gamma'])} +/- {_fmt(seir['se_gamma'])} (standard error)",
        f"  R0 = beta/gamma = {_fmt(seir['R0'])}",
        f"  RMSE exposed E    = {_fmt(seir['rmse_E'])}",
        f"  RMSE infectious I = {_fmt(seir['rmse_I'])}",
        f"  RMSE removed R    = {_fmt(seir['rmse_R'])}",
        f"  converged = {seir['converged']}",
        "",
    ]
    from pathlib import Path
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    return str(path)
