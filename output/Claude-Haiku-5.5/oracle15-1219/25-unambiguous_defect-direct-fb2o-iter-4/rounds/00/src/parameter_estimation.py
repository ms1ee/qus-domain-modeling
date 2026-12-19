"""Least-squares parameter estimation for the SI, SIR and SEIR models.

Each model is fitted to the derived real-data compartments. Several starting
points are tried and the best local optimum is kept, which mitigates the
convergence difficulties identified in the risk assessment.
"""

import logging
import math

import numpy as np
from scipy.optimize import least_squares

from models._validation import require_positive
from models.integrator import integrate_daily

logger = logging.getLogger(__name__)

RATE_UPPER_BOUND = 5.0
DT = 0.1
SIR_STARTS = [(b, g) for b in (0.05, 0.2, 0.5) for g in (0.05, 0.1, 0.3)]
SEIR_STARTS = SIR_STARTS
SI_STARTS = [(0.01,), (0.1,), (0.5,)]


def _as_series(name, values, min_length=3):
    """Convert to a 1-D float array and validate length and finiteness."""
    arr = np.asarray(values, dtype=float).ravel()
    if arr.size < min_length:
        raise ValueError(f"{name} needs at least {min_length} values, got {arr.size}")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contains non-finite values")
    return arr


def standard_errors(result):
    """Asymptotic standard errors from the Jacobian of a least-squares fit."""
    jac = np.asarray(result.jac, dtype=float)
    n_obs, n_par = result.fun.size, jac.shape[1]
    if n_obs <= n_par:
        return np.full(n_par, np.nan)
    sigma2 = 2.0 * result.cost / (n_obs - n_par)
    cov = sigma2 * np.linalg.pinv(jac.T @ jac)
    return np.sqrt(np.clip(np.diag(cov), 0.0, None))


def _best_fit(residual_fn, starts):
    """Run least squares from every start and return the lowest-cost result."""
    lower = np.zeros(len(starts[0]))
    upper = np.full(len(starts[0]), RATE_UPPER_BOUND)
    best = None
    for x0 in starts:
        try:
            res = least_squares(residual_fn, np.asarray(x0, dtype=float), bounds=(lower, upper))
        except (ValueError, FloatingPointError, np.linalg.LinAlgError) as exc:
            logger.warning("Fit from start %s failed: %s", x0, exc)
            continue
        if not np.all(np.isfinite(res.fun)):
            continue
        if best is None or res.cost < best.cost:
            best = res
    if best is None:
        raise RuntimeError("parameter estimation failed for all starting points")
    return best


def fit_si(series, population, dt=DT):
    """Fit the effective transmission rate ``beta_eff`` of the SI model to I(t).

    The contact rate is absorbed into the effective rate, so ``beta`` here
    equals ``beta * r``.
    """
    infected = _as_series("I", series["I"])
    population = require_positive("population", population)
    days = infected.size - 1
    i0 = max(infected[0], 1.0)
    y0 = np.array([population - i0, i0])

    def simulate(params):
        beta = params[0]

        def deriv(y):
            s, i = y
            flow = beta * s * i / population
            return np.array([-flow, flow])

        return integrate_daily(deriv, y0, days, dt)

    def residual(params):
        return simulate(params)[:, 1] - infected

    res = _best_fit(residual, SI_STARTS)
    return {
        "beta": float(res.x[0]),
        "beta_se": float(standard_errors(res)[0]),
        "rmse": float(np.sqrt(np.mean(res.fun ** 2))),
        "cost": float(res.cost),
        "days": days,
        "success": bool(res.success),
    }


def fit_sir(series, population, dt=DT):
    """Fit ``beta`` and ``gamma`` of the SIR model to the I and R series."""
    infected = _as_series("I", series["I"])
    removed = _as_series("R", series["R"])
    if infected.size != removed.size:
        raise ValueError("I and R series must have the same length")
    population = require_positive("population", population)
    days = infected.size - 1
    y0 = np.array([max(population - infected[0] - removed[0], 0.0), infected[0], removed[0]])

    def simulate(params):
        beta, gamma = params

        def deriv(y):
            s, i, _ = y
            flow = beta * s * i / population
            return np.array([-flow, flow - gamma * i, gamma * i])

        return integrate_daily(deriv, y0, days, dt)

    def residual(params):
        sim = simulate(params)
        return np.concatenate([sim[:, 1] - infected, sim[:, 2] - removed])

    res = _best_fit(residual, SIR_STARTS)
    beta, gamma = float(res.x[0]), float(res.x[1])
    se = standard_errors(res)
    return {
        "beta": beta,
        "gamma": gamma,
        "beta_se": float(se[0]),
        "gamma_se": float(se[1]),
        "R0": beta / gamma if gamma > 0 else float("inf"),
        "rmse": float(np.sqrt(np.mean(res.fun ** 2))),
        "cost": float(res.cost),
        "days": days,
        "success": bool(res.success),
    }


def fit_seir(series, population, sigma, dt=DT):
    """Fit ``beta`` and ``gamma`` of the SEIR model with ``sigma`` fixed.

    Here ``beta`` is the effective rate ``beta * r`` (contact rate absorbed).
    The residuals use the I and R series.
    """
    exposed = _as_series("E", series["E"])
    infected = _as_series("I", series["I"])
    removed = _as_series("R", series["R"])
    population = require_positive("population", population)
    sigma = require_positive("sigma", sigma)
    days = infected.size - 1
    y0 = np.array([
        max(population - exposed[0] - infected[0] - removed[0], 0.0),
        exposed[0], infected[0], removed[0],
    ])

    def simulate(params):
        beta, gamma = params

        def deriv(y):
            s, e, i, _ = y
            lam = beta * i / population
            return np.array([
                -lam * s,
                lam * s - sigma * e,
                sigma * e - gamma * i,
                gamma * i,
            ])

        return integrate_daily(deriv, y0, days, dt)

    def residual(params):
        sim = simulate(params)
        return np.concatenate([sim[:, 2] - infected, sim[:, 3] - removed])

    res = _best_fit(residual, SEIR_STARTS)
    beta, gamma = float(res.x[0]), float(res.x[1])
    se = standard_errors(res)
    return {
        "beta": beta,
        "gamma": gamma,
        "sigma": float(sigma),
        "beta_se": float(se[0]),
        "gamma_se": float(se[1]),
        "R0": beta / gamma if gamma > 0 else float("inf"),
        "rmse": float(np.sqrt(np.mean(res.fun ** 2))),
        "cost": float(res.cost),
        "days": days,
        "success": bool(res.success),
    }


def estimate_all(series, population, sigma):
    """Fit SI, SIR and SEIR models. Failures are recorded, not raised.

    Returns
    -------
    dict
        Keys ``"SI"``, ``"SIR"``, ``"SEIR"``; each value is a fit dictionary or
        ``{"error": message}``.
    """
    results = {}
    attempts = (
        ("SI", lambda: fit_si(series, population)),
        ("SIR", lambda: fit_sir(series, population)),
        ("SEIR", lambda: fit_seir(series, population, sigma)),
    )
    for name, runner in attempts:
        try:
            results[name] = runner()
            logger.info("%s fit: %s", name, results[name])
        except (ValueError, RuntimeError) as exc:
            logger.error("%s parameter estimation failed: %s", name, exc)
            results[name] = {"error": str(exc)}
    return results


def _fmt(value):
    """Format a float for reports, handling NaN and infinity."""
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return "nan" if value is None or math.isnan(value) else str(value)
    return f"{value:.6g}"


def write_parameter_estimation(fits, path, population, sigma, days):
    """Write fitted values, standard errors and fit quality to a text file."""
    from data_management import write_text_lines

    lines = [
        "Parameter estimation results",
        "=" * 40,
        f"Population N: {population:.0f}",
        f"Days of data: {days}",
        f"Fixed sigma (E->I rate, SEIR): {sigma}",
        "",
    ]
    for name in ("SI", "SIR", "SEIR"):
        fit = fits.get(name, {})
        lines.append(f"{name} model")
        if "error" in fit:
            lines.append(f"  estimation failed: {fit['error']}")
            lines.append("")
            continue
        if name == "SI":
            lines.append(
                f"  beta_eff (beta*r) = {_fmt(fit['beta'])} (SE {_fmt(fit['beta_se'])})"
            )
        else:
            lines.append(f"  beta = {_fmt(fit['beta'])} (SE {_fmt(fit['beta_se'])})")
            lines.append(f"  gamma = {_fmt(fit['gamma'])} (SE {_fmt(fit['gamma_se'])})")
            lines.append(f"  R0 = beta/gamma = {_fmt(fit['R0'])}")
        lines.append(f"  RMSE = {_fmt(fit['rmse'])}")
        lines.append(f"  converged = {fit['success']}")
        lines.append("")
    return write_text_lines(path, lines)
