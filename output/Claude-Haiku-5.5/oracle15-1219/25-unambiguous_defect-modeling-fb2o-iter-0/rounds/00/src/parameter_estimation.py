"""Parameter estimation for SIR and SEIR models fitted to observed data."""

from __future__ import annotations

import logging
import os
from typing import Callable, Dict, Optional, Sequence, Tuple

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

logger = logging.getLogger(__name__)

PENALTY = 1e6


def _sir_rhs(t, y, beta, gamma, population):
    """SIR right-hand side for solve_ivp."""
    s, i, r = y
    new = beta * s * i / population
    return [-new, new - gamma * i, gamma * i]


def _seir_rhs(t, y, beta, sigma, gamma, contact_rate, population):
    """SEIR right-hand side (only infectious I transmits) for solve_ivp."""
    s, e, i, r = y
    new = beta * contact_rate * s * i / population
    progression = sigma * e
    return [-new, new - progression, progression - gamma * i, gamma * i]


def _integrate(rhs: Callable, y0: Sequence[float], days: int,
               args: tuple) -> Optional[np.ndarray]:
    """Integrate daily; return None if the solver fails."""
    t_eval = np.arange(days + 1, dtype=float)
    try:
        sol = solve_ivp(rhs, (0.0, float(days)), y0, t_eval=t_eval,
                        args=args, method="LSODA", rtol=1e-6, atol=1e-6)
    except Exception:  # pylint: disable=broad-except
        return None
    if (not sol.success or sol.y.shape[1] != days + 1
            or not np.all(np.isfinite(sol.y))):
        return None
    return sol.y


def _as_series(values, name: str) -> np.ndarray:
    """Validate a 1-D finite observation series with at least two points."""
    arr = np.asarray(values, dtype=float)
    if arr.ndim != 1 or arr.size < 2:
        raise ValueError(f"observed {name} must be a 1-D series with >= 2 "
                         "values")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"observed {name} contains non-finite values")
    return arr


def _check_population(population: float) -> float:
    """Validate the population size."""
    population = float(population)
    if not population > 0:
        raise ValueError(f"population must be positive, got {population}")
    return population


def _error_metrics(observed: np.ndarray, predicted: np.ndarray) -> dict:
    """RMSE, MAE and MAPE (%) between observed and predicted series."""
    err = predicted - observed
    return {
        "rmse": float(np.sqrt(np.mean(err ** 2))),
        "mae": float(np.mean(np.abs(err))),
        "mape": float(np.mean(np.abs(err) / np.maximum(observed, 1.0))
                      * 100.0),
    }


def _standard_errors(result) -> np.ndarray:
    """Approximate parameter standard errors from the Jacobian."""
    n_res = result.fun.size
    n_par = result.x.size
    dof = max(n_res - n_par, 1)
    variance = 2.0 * result.cost / dof
    try:
        cov = np.linalg.pinv(result.jac.T @ result.jac) * variance
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        return np.full(n_par, np.nan)


def _least_squares_fit(name: str, simulate: Callable, observed: Dict[str,
                                                                    np.ndarray],
                       bounds: Tuple[np.ndarray, np.ndarray],
                       starts: Sequence[Sequence[float]]):
    """Multi-start bounded least-squares fit on scaled residuals.

    Returns:
        (least_squares result, predictions dict of arrays)
    """
    n_points = sum(v.size for v in observed.values())
    scales = {k: max(1.0, float(np.max(np.abs(v))))
              for k, v in observed.items()}

    def residuals(params: np.ndarray) -> np.ndarray:
        pred = simulate(params)
        if pred is None:
            return np.full(n_points, PENALTY)
        return np.concatenate([(pred[k] - observed[k]) / scales[k]
                               for k in observed])

    best = None
    for start in starts:
        try:
            result = least_squares(residuals, np.asarray(start, dtype=float),
                                   bounds=bounds)
        except Exception as exc:  # pylint: disable=broad-except
            logger.warning("%s fit from start %s failed: %s", name, start, exc)
            continue
        if best is None or result.cost < best.cost:
            best = result
    if best is None:
        raise RuntimeError(f"{name} parameter fitting failed for all starts")
    if not best.success:
        logger.warning("%s fit did not report full convergence: %s", name,
                       best.message)
    predictions = simulate(best.x)
    if predictions is None:
        raise RuntimeError(f"{name} simulation failed at the fitted optimum")
    return best, predictions


def fit_sir(observed_I, observed_R, population: float) -> dict:
    """Fit beta and gamma of the SIR model to observed I(t) and R(t).

    Args:
        observed_I: active infected series (daily).
        observed_R: removed series (daily).
        population: total population N.

    Returns:
        dict with model name, parameters, standard errors, R0, metrics and
        predictions.
    """
    i_obs = _as_series(observed_I, "I")
    r_obs = _as_series(observed_R, "R")
    if i_obs.size != r_obs.size:
        raise ValueError("observed I and R must have the same length")
    population = _check_population(population)
    days = i_obs.size - 1
    i0, r0 = float(i_obs[0]), float(r_obs[0])
    s0 = population - i0 - r0
    if s0 < 0:
        raise ValueError("initial infected and recovered exceed population")
    y0 = [s0, i0, r0]

    def simulate(params: np.ndarray) -> Optional[Dict[str, np.ndarray]]:
        beta, gamma = params
        sol = _integrate(_sir_rhs, y0, days, (beta, gamma, population))
        if sol is None:
            return None
        return {"S": sol[0], "I": sol[1], "R": sol[2]}

    bounds = (np.array([0.0, 1e-3]), np.array([5.0, 2.0]))
    starts = [(0.1, 0.05), (0.3, 0.1), (0.8, 0.2)]
    result, predictions = _least_squares_fit(
        "SIR", simulate, {"I": i_obs, "R": r_obs}, bounds, starts)
    beta, gamma = (float(v) for v in result.x)
    se = _standard_errors(result)
    return {
        "model": "SIR",
        "parameters": {"beta": beta, "gamma": gamma},
        "standard_errors": {"beta": float(se[0]), "gamma": float(se[1])},
        "R0": beta / gamma,
        "success": bool(result.success),
        "cost": float(result.cost),
        "metrics": {"I": _error_metrics(i_obs, predictions["I"]),
                    "R": _error_metrics(r_obs, predictions["R"])},
        "predictions": predictions,
    }


def fit_seir(observed_I, observed_R, observed_E, population: float,
             contact_rate: float) -> dict:
    """Fit beta, sigma and gamma of the SEIR model to observed I(t), R(t).

    The contact rate is fixed to ``contact_rate``; E(t) only provides the
    initial exposed count.

    Returns:
        dict with model name, parameters, standard errors, R0, metrics and
        predictions.
    """
    i_obs = _as_series(observed_I, "I")
    r_obs = _as_series(observed_R, "R")
    e_obs = _as_series(observed_E, "E")
    if not (i_obs.size == r_obs.size == e_obs.size):
        raise ValueError("observed series must have the same length")
    population = _check_population(population)
    contact_rate = float(contact_rate)
    if contact_rate <= 0:
        raise ValueError("contact_rate must be positive")
    days = i_obs.size - 1
    i0, r0, e0 = float(i_obs[0]), float(r_obs[0]), float(e_obs[0])
    s0 = population - e0 - i0 - r0
    if s0 < 0:
        raise ValueError("initial compartments exceed population")
    y0 = [s0, e0, i0, r0]

    def simulate(params: np.ndarray) -> Optional[Dict[str, np.ndarray]]:
        beta, sigma, gamma = params
        sol = _integrate(_seir_rhs, y0, days,
                         (beta, sigma, gamma, contact_rate, population))
        if sol is None:
            return None
        return {"S": sol[0], "E": sol[1], "I": sol[2], "R": sol[3]}

    bounds = (np.array([0.0, 0.01, 0.01]), np.array([5.0, 2.0, 2.0]))
    starts = [(0.03, 0.1, 0.1), (0.05, 0.2, 0.05), (0.02, 0.05, 0.2)]
    result, predictions = _least_squares_fit(
        "SEIR", simulate, {"I": i_obs, "R": r_obs}, bounds, starts)
    beta, sigma, gamma = (float(v) for v in result.x)
    se = _standard_errors(result)
    return {
        "model": "SEIR",
        "parameters": {"beta": beta, "sigma": sigma, "gamma": gamma,
                       "contact_rate": contact_rate},
        "standard_errors": {"beta": float(se[0]), "sigma": float(se[1]),
                            "gamma": float(se[2])},
        "R0": beta * contact_rate / gamma,
        "success": bool(result.success),
        "cost": float(result.cost),
        "metrics": {"I": _error_metrics(i_obs, predictions["I"]),
                    "R": _error_metrics(r_obs, predictions["R"])},
        "predictions": predictions,
    }


def estimate_parameters(data: Dict[str, np.ndarray], population: float,
                        contact_rate: float = 20.0) -> dict:
    """Fit both SIR and SEIR models to processed data.

    Args:
        data: dict with arrays "S", "E", "I", "R" (daily).
        population: total population N.
        contact_rate: fixed contact rate used by the SEIR fit.

    Returns:
        dict with keys "SIR" and "SEIR" holding the fit results.
    """
    results = {}
    results["SIR"] = fit_sir(data["I"], data["R"], population)
    results["SEIR"] = fit_seir(data["I"], data["R"], data["E"], population,
                               contact_rate)
    return results


def _fmt(value: float) -> str:
    """Format a float compactly (NaN-safe)."""
    return f"{value:.6g}"


def write_parameter_estimation(results: Dict[str, dict], path: str) -> str:
    """Write fitted parameters, standard errors and error metrics to a file.

    Returns:
        the path written.
    """
    lines = ["Parameter estimation results", "=" * 40, ""]
    for name, res in results.items():
        lines.append(f"Model: {name}")
        for key, value in res["parameters"].items():
            se = res["standard_errors"].get(key, float("nan"))
            lines.append(f"  {key:<14} = {_fmt(value)} +/- {_fmt(se)} "
                         "(standard error)")
        lines.append(f"  R0 = {_fmt(res['R0'])}")
        lines.append(f"  optimiser converged: {res['success']}, "
                     f"cost = {_fmt(res['cost'])}")
        for series, metric in res["metrics"].items():
            lines.append(f"  {series} errors: RMSE = {_fmt(metric['rmse'])}, "
                         f"MAE = {_fmt(metric['mae'])}, "
                         f"MAPE = {_fmt(metric['mape'])}%")
        lines.append("")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    logger.info("wrote %s", path)
    return path
