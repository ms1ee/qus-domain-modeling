"""Parameter estimation for the SIR and SEIR models using observed data.

The observed daily series (active infections I, removed R, and the derived S
and E) are compared with ODE simulations started from the first observation.
Two algorithms are combined: multi-start bounded least squares
(trust-region reflective) followed by Nelder-Mead refinement of the sum of
squares. Standard errors use the Gauss-Newton covariance approximation.
"""

from __future__ import annotations

import logging
import math

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares, minimize

from reporting import write_text
from validation import check_number

logger = logging.getLogger(__name__)

SIR_NAMES = ("beta", "gamma")
SEIR_NAMES = ("beta", "sigma", "gamma")
PENALTY = 1e3


def _sir_rhs(t, y, beta, gamma, population):
    s, i, _ = y
    new = beta * s * i / population
    return [-new, new - gamma * i, gamma * i]


def _seir_rhs(t, y, beta, sigma, gamma, population):
    s, e, i, _ = y
    new = beta * s * i / population
    return [-new, new - sigma * e, sigma * e - gamma * i, gamma * i]


def _simulate(rhs, y0, params, population, n_days):
    """Integrate an ODE model at daily resolution; None if it fails."""
    t_eval = np.arange(n_days, dtype=float)
    try:
        sol = solve_ivp(rhs, (0.0, float(t_eval[-1])), y0, t_eval=t_eval,
                        args=(*params, population), method="LSODA",
                        rtol=1e-6, atol=1e-8)
    except (ValueError, FloatingPointError, ArithmeticError):
        return None
    if (not sol.success or sol.y.shape[1] != n_days
            or not np.all(np.isfinite(sol.y))):
        return None
    return sol.y


def _check_observed(observed):
    """Validate observed series; returns (arrays dict, number of days)."""
    keys = ("S", "E", "I", "R")
    for key in keys:
        if key not in observed:
            raise ValueError(f"observed data is missing series '{key}'")
    arrays = {key: np.asarray(observed[key], dtype=float) for key in keys}
    lengths = {arr.size for arr in arrays.values()}
    if len(lengths) != 1:
        raise ValueError("observed series have different lengths")
    n_days = lengths.pop()
    if n_days < 5:
        raise ValueError("at least 5 observations are needed for estimation")
    if any(not np.all(np.isfinite(arr)) for arr in arrays.values()):
        raise ValueError("observed series contain NaN or infinite values")
    return arrays, n_days


def _scale(values):
    return float(max(np.max(np.abs(values)), 1.0))


def _standard_errors(jac, residuals):
    """Standard errors from the Gauss-Newton covariance approximation."""
    n_obs, n_par = jac.shape
    dof = max(n_obs - n_par, 1)
    sigma2 = float(np.sum(residuals ** 2)) / dof
    try:
        cov = np.linalg.pinv(jac.T @ jac) * sigma2
    except np.linalg.LinAlgError:
        return np.full(n_par, float("nan"))
    return np.sqrt(np.clip(np.diag(cov), 0.0, None))


def _fit(residuals, starts, lower, upper):
    """Fit parameters: multi-start least squares, then Nelder-Mead refinement.

    Returns a dict with keys params, std_errors, sse and algorithm.
    """
    best = None
    for start in starts:
        x0 = np.clip(np.asarray(start, dtype=float), lower, upper)
        try:
            res = least_squares(residuals, x0, bounds=(lower, upper),
                                method="trf", x_scale="jac", max_nfev=300)
        except (ValueError, RuntimeError, FloatingPointError) as exc:
            logger.warning("least squares failed from %s: %s", start, exc)
            continue
        if best is None or res.cost < best.cost:
            best = res
    if best is None:
        raise RuntimeError("parameter fitting failed for all starting points")

    algorithm = "multi-start least squares (trf)"

    def objective(x):
        return float(np.sum(residuals(np.clip(x, lower, upper)) ** 2))

    nm = minimize(objective, best.x, method="Nelder-Mead",
                  options={"maxiter": 600, "xatol": 1e-7, "fatol": 1e-10})
    refined_start = np.clip(nm.x, lower, upper)
    if objective(refined_start) < 2.0 * best.cost:
        try:
            refined = least_squares(residuals, refined_start,
                                    bounds=(lower, upper), method="trf",
                                    x_scale="jac", max_nfev=200)
            if refined.cost < best.cost:
                best = refined
            algorithm += " + Nelder-Mead refinement"
        except (ValueError, RuntimeError, FloatingPointError) as exc:
            logger.warning("refinement step failed: %s", exc)

    return {
        "params": np.asarray(best.x, dtype=float),
        "std_errors": _standard_errors(best.jac, best.fun),
        "sse": float(np.sum(best.fun ** 2)),
        "algorithm": algorithm,
    }


def _build_result(model, names, fit, predicted, observed):
    """Assemble the public result dictionary of a model fit."""
    params = {name: float(v) for name, v in zip(names, fit["params"])}
    errors = {name: float(v) for name, v in zip(names, fit["std_errors"])}
    metrics = {}
    for key in ("I", "R"):
        resid = predicted[key] - observed[key]
        ss_res = float(np.sum(resid ** 2))
        ss_tot = float(np.sum((observed[key] - observed[key].mean()) ** 2))
        metrics[f"rmse_{key}"] = math.sqrt(ss_res / resid.size)
        metrics[f"r2_{key}"] = (1.0 - ss_res / ss_tot
                                if ss_tot > 0 else float("nan"))
    return {
        "model": model,
        "parameters": params,
        "std_errors": errors,
        "R0": params["beta"] / params["gamma"],
        "algorithm": fit["algorithm"],
        "sse": fit["sse"],
        "metrics": metrics,
        "predicted": predicted,
    }


def fit_sir(observed, population):
    """Estimate beta and gamma of the SIR model from observed series.

    ``observed`` is a dict with arrays S, E, I, R (E is ignored). Returns a
    result dict (see _build_result) including the fitted "predicted" series.
    """
    obs, n_days = _check_observed(observed)
    total = check_number("population", population, minimum=0, strict_min=True)
    y0 = np.array([obs["S"][0], obs["I"][0], obs["R"][0]], dtype=float)
    scale_i, scale_r = _scale(obs["I"]), _scale(obs["R"])

    def residuals(params):
        sim = _simulate(_sir_rhs, y0, params, total, n_days)
        if sim is None:
            return np.full(2 * n_days, PENALTY)
        return np.concatenate([(sim[1] - obs["I"]) / scale_i,
                               (sim[2] - obs["R"]) / scale_r])

    fit = _fit(residuals,
               starts=[(0.2, 0.1), (0.5, 0.1), (0.1, 0.05)],
               lower=np.array([1e-4, 1e-4]),
               upper=np.array([5.0, 5.0]))
    sim = _simulate(_sir_rhs, y0, fit["params"], total, n_days)
    if sim is None:
        raise RuntimeError("SIR simulation failed at the fitted parameters")
    predicted = {"S": sim[0], "I": sim[1], "R": sim[2]}
    return _build_result("SIR", SIR_NAMES, fit, predicted, obs)


def fit_seir(observed, population):
    """Estimate beta, sigma and gamma of the SEIR model from observed series.

    The fit uses the I and R series; E and S are used only for initial values.
    """
    obs, n_days = _check_observed(observed)
    total = check_number("population", population, minimum=0, strict_min=True)
    y0 = np.array([obs["S"][0], obs["E"][0], obs["I"][0], obs["R"][0]],
                  dtype=float)
    scale_i, scale_r = _scale(obs["I"]), _scale(obs["R"])

    def residuals(params):
        sim = _simulate(_seir_rhs, y0, params, total, n_days)
        if sim is None:
            return np.full(2 * n_days, PENALTY)
        return np.concatenate([(sim[2] - obs["I"]) / scale_i,
                               (sim[3] - obs["R"]) / scale_r])

    fit = _fit(residuals,
               starts=[(0.3, 0.2, 0.1), (0.6, 0.5, 0.2), (0.2, 0.1, 0.05)],
               lower=np.array([1e-4, 1e-3, 1e-4]),
               upper=np.array([5.0, 5.0, 5.0]))
    sim = _simulate(_seir_rhs, y0, fit["params"], total, n_days)
    if sim is None:
        raise RuntimeError("SEIR simulation failed at the fitted parameters")
    predicted = {"S": sim[0], "E": sim[1], "I": sim[2], "R": sim[3]}
    return _build_result("SEIR", SEIR_NAMES, fit, predicted, obs)


def write_parameter_report(estimates, path, population, n_days):
    """Write fitted parameters, standard errors and fit metrics to a text file.

    ``estimates`` maps "SIR"/"SEIR" to result dicts (missing entries are
    reported as not available).
    """
    lines = [
        "Parameter estimation results",
        "=" * 40,
        f"Population N: {population:,.0f}",
        f"Observation window: {n_days} daily values",
        "Fitted series: active infections I(t) and removed R(t)",
        "",
    ]
    for label in ("SIR", "SEIR"):
        result = estimates.get(label)
        lines.append(f"[{label}]")
        if result is None:
            lines.append("  not available (estimation failed, see log)")
            lines.append("")
            continue
        lines.append(f"  algorithm: {result['algorithm']}")
        for name, value in result["parameters"].items():
            error = result["std_errors"][name]
            lines.append(f"  {name} = {value:.6g} +/- {error:.3g} "
                         "(standard error)")
        lines.append(f"  R0 (beta/gamma) = {result['R0']:.4f}")
        lines.append(f"  SSE = {result['sse']:.6g}")
        for key, value in result["metrics"].items():
            lines.append(f"  {key} = {value:.6g}")
        lines.append("")
    return write_text(path, lines)
