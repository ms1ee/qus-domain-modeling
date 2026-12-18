"""Parameter estimation for SIR and SEIR models fitted to processed real data.

Fitting minimises normalised residuals of the infectious (I) and removed (R)
series. Several random starting points are optimised with bounded
least squares (trust-region reflective); the best result is polished with
Nelder-Mead and re-optimised. Standard errors come from the Jacobian at the
optimum.
"""

from __future__ import annotations

import logging
from typing import Any, Callable, Dict, Sequence, Tuple

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares, minimize

logger = logging.getLogger(__name__)

SIR_BOUNDS: Sequence[Tuple[float, float]] = ((1e-4, 5.0), (1e-4, 2.0))          # beta, gamma
SEIR_BOUNDS: Sequence[Tuple[float, float]] = ((1e-4, 5.0), (1e-2, 2.0), (1e-4, 2.0))  # beta, sigma, gamma


def _sir_rhs(_t: float, y: Sequence[float], N: float, beta: float, gamma: float) -> list:
    """SIR right-hand side for solve_ivp."""
    S, I, _R = y
    new_inf = beta * S * I / N
    return [-new_inf, new_inf - gamma * I, gamma * I]


def _seir_rhs(_t: float, y: Sequence[float], N: float, beta: float, sigma: float, gamma: float) -> list:
    """SEIR right-hand side for solve_ivp."""
    S, E, I, _R = y
    new_inf = beta * S * I / N
    return [-new_inf, new_inf - sigma * E, sigma * E - gamma * I, gamma * I]


def _require_series(data: Dict[str, Any], keys: Sequence[str]) -> Tuple[Dict[str, np.ndarray], int]:
    """Validate that the requested series exist, are equal length and finite."""
    series: Dict[str, np.ndarray] = {}
    length = None
    for key in keys:
        if key not in data:
            raise ValueError(f"missing data series {key!r}")
        arr = np.asarray(data[key], dtype=float)
        if arr.ndim != 1:
            raise ValueError(f"data series {key!r} must be one-dimensional")
        if length is None:
            length = arr.size
        elif arr.size != length:
            raise ValueError("all data series must have the same length")
        if not np.all(np.isfinite(arr)):
            raise ValueError(f"data series {key!r} contains non-finite values")
        series[key] = arr
    if length is None or length < 3:
        raise ValueError("at least 3 data points are required for parameter estimation")
    return series, length


def _simulate(rhs: Callable, y0: np.ndarray, n_points: int, args: tuple) -> np.ndarray | None:
    """Integrate the model on daily grid 0..n-1. Returns array (states, n) or None."""
    try:
        sol = solve_ivp(
            rhs,
            (0.0, float(n_points - 1)),
            y0,
            t_eval=np.arange(n_points, dtype=float),
            args=args,
            method="LSODA",
            rtol=1e-6,
            atol=1e-3,
        )
    except Exception as exc:  # solver failures are treated as infeasible parameters
        logger.debug("solve_ivp failed: %s", exc)
        return None
    if not sol.success or sol.y.shape[1] != n_points:
        return None
    return sol.y


def _make_residual(
    rhs: Callable,
    y0: np.ndarray,
    n_points: int,
    N: float,
    build_args: Callable[[float, np.ndarray], tuple],
    idx_I: int,
    idx_R: int,
    obs_I: np.ndarray,
    obs_R: np.ndarray,
) -> Callable[[np.ndarray], np.ndarray]:
    """Build the normalised residual function for least squares."""
    scale_I = max(float(np.max(np.abs(obs_I))), 1.0)
    scale_R = max(float(np.max(np.abs(obs_R))), 1.0)
    penalty = 1e3

    def residual(theta: np.ndarray) -> np.ndarray:
        pred = _simulate(rhs, y0, n_points, build_args(N, theta))
        if pred is None:
            return np.full(2 * n_points, penalty)
        res = np.concatenate(
            ((pred[idx_I] - obs_I) / scale_I, (pred[idx_R] - obs_R) / scale_R)
        )
        return np.nan_to_num(res, nan=penalty, posinf=penalty, neginf=-penalty)

    return residual


def _standard_errors(jac: np.ndarray, cost: float, n_residuals: int, n_params: int) -> np.ndarray:
    """Approximate standard errors of the parameters from the Jacobian."""
    dof = max(n_residuals - n_params, 1)
    s2 = 2.0 * cost / dof
    try:
        cov = np.linalg.pinv(jac.T @ jac) * s2
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        return np.full(n_params, np.nan)


def _fit_model(
    name: str,
    rhs: Callable,
    y0: np.ndarray,
    N: float,
    build_args: Callable[[float, np.ndarray], tuple],
    idx_I: int,
    idx_R: int,
    obs_I: np.ndarray,
    obs_R: np.ndarray,
    bounds: Sequence[Tuple[float, float]],
    names: Sequence[str],
    n_starts: int,
    seed: int,
    state_names: Sequence[str],
) -> Dict[str, Any]:
    """Multi-start bounded least squares followed by Nelder-Mead polishing."""
    n_points = obs_I.size
    residual = _make_residual(rhs, y0, n_points, N, build_args, idx_I, idx_R, obs_I, obs_R)
    lower = np.array([b[0] for b in bounds], dtype=float)
    upper = np.array([b[1] for b in bounds], dtype=float)
    bounds_pair = (lower, upper)

    rng = np.random.default_rng(seed)
    starts = [0.5 * (lower + upper)]
    starts += [rng.uniform(lower, upper) for _ in range(max(0, int(n_starts) - 1))]

    candidates = []
    for x0 in starts:
        try:
            candidates.append(
                least_squares(residual, x0, bounds=bounds_pair, method="trf",
                              x_scale="jac", max_nfev=200)
            )
        except Exception as exc:
            logger.warning("%s: a fitting start failed: %s", name, exc)
    if not candidates:
        raise RuntimeError(f"{name} parameter fitting failed for all starting points")
    best = min(candidates, key=lambda res: res.cost)
    method = "least_squares (trf, multi-start)"

    try:
        nm = minimize(
            lambda th: 0.5 * float(np.sum(residual(th) ** 2)),
            best.x,
            method="Nelder-Mead",
            bounds=list(zip(lower, upper)),
            options={"maxiter": 300, "xatol": 1e-8, "fatol": 1e-10},
        )
        refined = least_squares(
            residual,
            np.clip(nm.x, lower, upper),
            bounds=bounds_pair,
            method="trf",
            x_scale="jac",
            max_nfev=100,
        )
        if refined.cost < best.cost:
            best = refined
            method = "least_squares + Nelder-Mead polish"
    except Exception as exc:
        logger.warning("%s: Nelder-Mead polishing skipped: %s", name, exc)

    theta = np.asarray(best.x, dtype=float)
    pred = _simulate(rhs, y0, n_points, build_args(N, theta))
    if pred is None:
        raise RuntimeError(f"{name} final simulation failed")
    diff_I = pred[idx_I] - obs_I
    diff_R = pred[idx_R] - obs_R
    se = _standard_errors(np.asarray(best.jac), float(best.cost), best.fun.size, theta.size)
    parameters = {key: float(val) for key, val in zip(names, theta)}
    std_errors = {key: float(val) for key, val in zip(names, se)}
    relative = {
        key: (std_errors[key] / abs(parameters[key]) if parameters[key] != 0 else float("nan"))
        for key in names
    }
    logger.info("%s fitted: %s (method: %s)", name, parameters, method)
    return {
        "model": name,
        "parameter_names": list(names),
        "parameters": parameters,
        "std_errors": std_errors,
        "relative_errors": relative,
        "rmse": {"I": float(np.sqrt(np.mean(diff_I ** 2))), "R": float(np.sqrt(np.mean(diff_R ** 2)))},
        "mae": {"I": float(np.mean(np.abs(diff_I))), "R": float(np.mean(np.abs(diff_R)))},
        "cost": float(best.cost),
        "success": bool(best.success),
        "message": str(best.message),
        "method": method,
        "n_points": int(n_points),
        "N": float(N),
        "initial_state": y0.tolist(),
        "state_names": list(state_names),
        "trajectory": pred.T.copy(),
    }


def estimate_sir_parameters(
    data: Dict[str, Any], n_starts: int = 5, seed: int = 0
) -> Dict[str, Any]:
    """Fit beta and gamma of the SIR model to daily S, I, R data.

    Args:
        data: dict with equal-length arrays "S", "I", "R".
        n_starts: number of random starting points.
        seed: random seed for the starting points.

    Returns:
        dict with fitted parameters, standard errors, derived R0, error metrics
        and the fitted trajectory (n, 3) with columns S, I, R.
    """
    series, _n = _require_series(data, ("S", "I", "R"))
    y0 = np.maximum(np.array([series["S"][0], series["I"][0], series["R"][0]], dtype=float), 0.0)
    N = float(y0.sum())
    if N <= 0:
        raise ValueError("SIR estimation requires a positive total population")
    fit = _fit_model(
        name="SIR",
        rhs=_sir_rhs,
        y0=y0,
        N=N,
        build_args=lambda n_val, th: (n_val, float(th[0]), float(th[1])),
        idx_I=1,
        idx_R=2,
        obs_I=series["I"],
        obs_R=series["R"],
        bounds=SIR_BOUNDS,
        names=("beta", "gamma"),
        n_starts=n_starts,
        seed=seed,
        state_names=("S", "I", "R"),
    )
    beta = fit["parameters"]["beta"]
    gamma = fit["parameters"]["gamma"]
    fit["derived"] = {
        "R0_basic": beta / gamma if gamma > 0 else float("nan"),
        "infectious_period_days": 1.0 / gamma if gamma > 0 else float("nan"),
    }
    return fit


def estimate_seir_parameters(
    data: Dict[str, Any], n_starts: int = 5, seed: int = 0
) -> Dict[str, Any]:
    """Fit beta, sigma and gamma of the SEIR model to daily S, E, I, R data.

    Returns:
        dict like ``estimate_sir_parameters`` with trajectory columns S, E, I, R.
    """
    series, _n = _require_series(data, ("S", "E", "I", "R"))
    y0 = np.maximum(
        np.array([series["S"][0], series["E"][0], series["I"][0], series["R"][0]], dtype=float),
        0.0,
    )
    N = float(y0.sum())
    if N <= 0:
        raise ValueError("SEIR estimation requires a positive total population")
    fit = _fit_model(
        name="SEIR",
        rhs=_seir_rhs,
        y0=y0,
        N=N,
        build_args=lambda n_val, th: (n_val, float(th[0]), float(th[1]), float(th[2])),
        idx_I=2,
        idx_R=3,
        obs_I=series["I"],
        obs_R=series["R"],
        bounds=SEIR_BOUNDS,
        names=("beta", "sigma", "gamma"),
        n_starts=n_starts,
        seed=seed,
        state_names=("S", "E", "I", "R"),
    )
    beta = fit["parameters"]["beta"]
    sigma = fit["parameters"]["sigma"]
    gamma = fit["parameters"]["gamma"]
    fit["derived"] = {
        "R0_basic": beta / gamma if gamma > 0 else float("nan"),
        "incubation_period_days": 1.0 / sigma if sigma > 0 else float("nan"),
        "infectious_period_days": 1.0 / gamma if gamma > 0 else float("nan"),
    }
    return fit
