"""Parameter estimation for the SIR and SEIR models fitted to observed data.

Least-squares fitting (scipy.optimize.least_squares, trust-region reflective)
is run from several starting points and the best fit is kept. Standard errors
come from the Jacobian at the optimum.
"""

import logging
import warnings

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares

from models.common import check_positive

logger = logging.getLogger(__name__)

SIR_STARTS = ((0.1, 0.05), (0.3, 0.1), (0.6, 0.2), (1.0, 0.5))
SEIR_STARTS = ((0.3, 0.2, 0.1), (0.6, 0.2, 0.1), (1.0, 0.3, 0.2))
LOWER_BOUND = 1e-6
UPPER_BOUND = 5.0


def _sir_ode(y, t, beta, gamma, n_pop):
    s, i, r = y
    infection = beta * s * i / n_pop
    return [-infection, infection - gamma * i, gamma * i]


def _seir_ode(y, t, beta_eff, sigma, gamma, n_pop):
    s, e, i, r = y
    infection = beta_eff * s * i / n_pop
    return [-infection, infection - sigma * e, sigma * e - gamma * i, gamma * i]


def _integrate(ode, y0, t, args):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return odeint(ode, y0, t, args=args)


def _as_series(name, values):
    arr = np.asarray(values, dtype=float).ravel()
    if arr.size == 0 or not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} must be a non-empty finite series")
    return arr


def _standard_errors(jacobian, residual, n_params):
    """Approximate standard errors from J^T J and the residual variance."""
    if jacobian is None:
        return np.full(n_params, np.nan)
    dof = max(residual.size - n_params, 1)
    s2 = float(np.sum(residual ** 2)) / dof
    try:
        cov = np.linalg.pinv(jacobian.T @ jacobian) * s2
        return np.sqrt(np.abs(np.diag(cov)))
    except np.linalg.LinAlgError:
        return np.full(n_params, np.nan)


def _r_squared(observed, predicted):
    ss_res = float(np.sum((observed - predicted) ** 2))
    ss_tot = float(np.sum((observed - np.mean(observed)) ** 2))
    if ss_tot == 0:
        return float("nan")
    return 1.0 - ss_res / ss_tot


def _best_fit(residual_fn, starts, n_params):
    """Run least squares from every starting point and return the best result."""
    lower = [LOWER_BOUND] * n_params
    upper = [UPPER_BOUND] * n_params
    best = None
    for x0 in starts:
        try:
            fit = least_squares(
                residual_fn,
                x0=np.asarray(x0, dtype=float),
                bounds=(lower, upper),
                x_scale="jac",
                method="trf",
                max_nfev=2000,
            )
        except (ValueError, np.linalg.LinAlgError) as exc:
            logger.warning("Fit from start %s failed: %s", x0, exc)
            continue
        if best is None or fit.cost < best.cost:
            best = fit
    return best


def estimate_sir(I_obs, R_obs, population, starts=SIR_STARTS):
    """Fit beta and gamma of the SIR model to active infected I and recovered R.

    Returns:
        dict with keys: model, success, beta, beta_se, gamma, gamma_se, R0,
        rmse_I, r2_I, cost, fitted_I, fitted_R.
    """
    i_obs = _as_series("I_obs", I_obs)
    r_obs = _as_series("R_obs", R_obs)
    if i_obs.size != r_obs.size:
        raise ValueError("I_obs and R_obs must have the same length")
    if i_obs.size < 3:
        raise ValueError("at least 3 observations are required")
    n_pop = check_positive("population", population)

    t = np.arange(i_obs.size, dtype=float)
    i0 = max(float(i_obs[0]), 1.0)
    r0 = max(float(r_obs[0]), 0.0)
    s0 = n_pop - i0 - r0
    if s0 <= 0:
        raise ValueError("initial infected and recovered exceed the population")
    y0 = [s0, i0, r0]
    scale = max(float(np.max(i_obs)), float(np.max(r_obs)), 1.0)

    def residual(p):
        sim = _integrate(_sir_ode, y0, t, (p[0], p[1], n_pop))
        res = np.concatenate(((sim[:, 1] - i_obs) / scale, (sim[:, 2] - r_obs) / scale))
        return np.nan_to_num(res, nan=1e3, posinf=1e3, neginf=-1e3)

    fit = _best_fit(residual, starts, 2)
    if fit is None:
        return {"model": "SIR", "success": False, "beta": np.nan, "beta_se": np.nan,
                "gamma": np.nan, "gamma_se": np.nan, "R0": np.nan, "rmse_I": np.nan,
                "r2_I": np.nan, "cost": np.nan, "fitted_I": None, "fitted_R": None}

    beta, gamma = float(fit.x[0]), float(fit.x[1])
    se = _standard_errors(fit.jac, fit.fun, 2)
    sim = _integrate(_sir_ode, y0, t, (beta, gamma, n_pop))
    rmse = float(np.sqrt(np.mean((sim[:, 1] - i_obs) ** 2)))
    return {
        "model": "SIR",
        "success": bool(fit.success),
        "beta": beta,
        "beta_se": float(se[0]),
        "gamma": gamma,
        "gamma_se": float(se[1]),
        "R0": beta / gamma,
        "rmse_I": rmse,
        "r2_I": _r_squared(i_obs, sim[:, 1]),
        "cost": float(fit.cost),
        "fitted_I": sim[:, 1],
        "fitted_R": sim[:, 2],
    }


def estimate_seir(I_obs, R_obs, population, E0=0.0, starts=SEIR_STARTS):
    """Fit beta_eff (= beta * r), sigma and gamma of the SEIR model.

    Exposed counts are not observed, so the fit uses I and R only; E0 sets
    the initial exposed count.

    Returns:
        dict with keys: model, success, beta_eff, beta_eff_se, sigma, sigma_se,
        gamma, gamma_se, R0, rmse_I, r2_I, cost, fitted_I, fitted_R.
    """
    i_obs = _as_series("I_obs", I_obs)
    r_obs = _as_series("R_obs", R_obs)
    if i_obs.size != r_obs.size:
        raise ValueError("I_obs and R_obs must have the same length")
    if i_obs.size < 4:
        raise ValueError("at least 4 observations are required for SEIR fitting")
    n_pop = check_positive("population", population)

    t = np.arange(i_obs.size, dtype=float)
    e0 = max(float(E0), 0.0)
    i0 = max(float(i_obs[0]), 1.0)
    r0 = max(float(r_obs[0]), 0.0)
    s0 = n_pop - e0 - i0 - r0
    if s0 <= 0:
        raise ValueError("initial compartments exceed the population")
    y0 = [s0, e0, i0, r0]
    scale = max(float(np.max(i_obs)), float(np.max(r_obs)), 1.0)

    def residual(p):
        sim = _integrate(_seir_ode, y0, t, (p[0], p[1], p[2], n_pop))
        res = np.concatenate(((sim[:, 2] - i_obs) / scale, (sim[:, 3] - r_obs) / scale))
        return np.nan_to_num(res, nan=1e3, posinf=1e3, neginf=-1e3)

    fit = _best_fit(residual, starts, 3)
    if fit is None:
        return {"model": "SEIR", "success": False, "beta_eff": np.nan, "beta_eff_se": np.nan,
                "sigma": np.nan, "sigma_se": np.nan, "gamma": np.nan, "gamma_se": np.nan,
                "R0": np.nan, "rmse_I": np.nan, "r2_I": np.nan, "cost": np.nan,
                "fitted_I": None, "fitted_R": None}

    beta_eff, sigma, gamma = (float(v) for v in fit.x)
    se = _standard_errors(fit.jac, fit.fun, 3)
    sim = _integrate(_seir_ode, y0, t, (beta_eff, sigma, gamma, n_pop))
    rmse = float(np.sqrt(np.mean((sim[:, 2] - i_obs) ** 2)))
    return {
        "model": "SEIR",
        "success": bool(fit.success),
        "beta_eff": beta_eff,
        "beta_eff_se": float(se[0]),
        "sigma": sigma,
        "sigma_se": float(se[1]),
        "gamma": gamma,
        "gamma_se": float(se[2]),
        "R0": beta_eff / gamma,
        "rmse_I": rmse,
        "r2_I": _r_squared(i_obs, sim[:, 2]),
        "cost": float(fit.cost),
        "fitted_I": sim[:, 2],
        "fitted_R": sim[:, 3],
    }


def write_estimation_report(sir_result, seir_result, path, n_points):
    """Write the fitted parameter values and errors to a text file."""
    lines = [
        "Parameter estimation results",
        "=" * 40,
        f"Observation points: {n_points} (days)",
        "",
    ]

    def fmt(value, se=None):
        if value is None or (isinstance(value, float) and np.isnan(value)):
            return "nan"
        if se is None or (isinstance(se, float) and np.isnan(se)):
            return f"{value:.6f}"
        return f"{value:.6f} +/- {se:.6f}"

    lines.append("SIR model (fitted to I and R)")
    lines.append(f"  success      : {sir_result['success']}")
    lines.append(f"  beta         : {fmt(sir_result['beta'], sir_result['beta_se'])}")
    lines.append(f"  gamma        : {fmt(sir_result['gamma'], sir_result['gamma_se'])}")
    lines.append(f"  R0 (beta/g)  : {fmt(sir_result['R0'])}")
    lines.append(f"  RMSE (I)     : {fmt(sir_result['rmse_I'])}")
    lines.append(f"  R^2 (I)      : {fmt(sir_result['r2_I'])}")
    lines.append("")
    lines.append("SEIR model (fitted to I and R)")
    lines.append(f"  success      : {seir_result['success']}")
    lines.append(f"  beta*r       : {fmt(seir_result['beta_eff'], seir_result['beta_eff_se'])}")
    lines.append(f"  sigma        : {fmt(seir_result['sigma'], seir_result['sigma_se'])}")
    lines.append(f"  gamma        : {fmt(seir_result['gamma'], seir_result['gamma_se'])}")
    lines.append(f"  R0 (beta*r/g): {fmt(seir_result['R0'])}")
    lines.append(f"  RMSE (I)     : {fmt(seir_result['rmse_I'])}")
    lines.append(f"  R^2 (I)      : {fmt(seir_result['r2_I'])}")
    lines.append("")

    from pathlib import Path
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    logger.info("Parameter estimation written to %s.", target)
    return str(target)
