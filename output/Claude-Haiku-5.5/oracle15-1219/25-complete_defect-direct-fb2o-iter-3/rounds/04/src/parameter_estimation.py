"""Parameter estimation for SI, SIR and SEIR models fitted to observed compartments."""

from __future__ import annotations

import logging
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

logger = logging.getLogger(__name__)

PENALTY = 1.0e6


def _rhs_si(t: float, y: Sequence[float], k: float, population: float) -> List[float]:
    """SI right-hand side with combined rate k = beta*r."""
    s, i = y
    new = k * s * i / population
    return [-new, new]


def _rhs_sir(t: float, y: Sequence[float], beta: float, gamma: float,
             population: float) -> List[float]:
    """SIR right-hand side."""
    s, i, r = y
    new = beta * s * i / population
    return [-new, new - gamma * i, gamma * i]


def _rhs_seir(t: float, y: Sequence[float], beta: float, sigma: float,
              gamma: float, population: float) -> List[float]:
    """SEIR right-hand side."""
    s, e, i, r = y
    new = beta * s * i / population
    return [-new, new - sigma * e, sigma * e - gamma * i, gamma * i]


def _simulate(rhs: Callable[..., List[float]], y0: Sequence[float],
              t_eval: np.ndarray, args: tuple) -> Optional[np.ndarray]:
    """Solve an ODE on the observation grid; return None if the solver fails."""
    sol = solve_ivp(rhs, (float(t_eval[0]), float(t_eval[-1])), list(y0),
                    t_eval=t_eval, args=args, method="LSODA",
                    rtol=1e-8, atol=1e-8)
    if not sol.success or sol.y.shape[1] != len(t_eval) or not np.all(np.isfinite(sol.y)):
        return None
    return sol.y


def _validate_series(name: str, values: Any, min_length: int = 3) -> np.ndarray:
    """Convert to a finite 1-D float array of at least ``min_length`` points."""
    arr = np.asarray(values, dtype=float)
    if arr.ndim != 1 or arr.size < min_length or not np.all(np.isfinite(arr)):
        raise ValueError(f"observed series {name} must be a finite 1-D array with >= {min_length} points")
    return arr


def _run_least_squares(residual_fn: Callable[[np.ndarray], np.ndarray],
                       lower: Sequence[float], upper: Sequence[float],
                       starts: Sequence[Sequence[float]]) -> Any:
    """Multi-start bounded least squares; returns the best solution found.

    Raises:
        RuntimeError: if every starting point fails.
    """
    lo = np.asarray(lower, dtype=float)
    hi = np.asarray(upper, dtype=float)
    best = None
    for start in starts:
        x0 = np.clip(np.asarray(start, dtype=float), lo + 1e-8, hi - 1e-8)
        try:
            res = least_squares(residual_fn, x0, bounds=(lo, hi), method="trf",
                                xtol=1e-10, ftol=1e-10, gtol=1e-10, max_nfev=500)
        except (ValueError, RuntimeError) as exc:
            logger.warning("least-squares start %s failed: %s", list(start), exc)
            continue
        if best is None or res.cost < best.cost:
            best = res
    if best is None:
        raise RuntimeError("all starting points failed to converge")
    return best


def _standard_errors(res: Any) -> np.ndarray:
    """Asymptotic standard errors from the Jacobian at the solution."""
    n_obs = res.fun.size
    n_par = res.x.size
    dof = max(n_obs - n_par, 1)
    s2 = 2.0 * res.cost / dof
    try:
        cov = np.linalg.pinv(res.jac.T @ res.jac) * s2
    except np.linalg.LinAlgError:
        return np.full(n_par, np.nan)
    return np.sqrt(np.clip(np.diag(cov), 0.0, None))


def _package(model: str, names: Sequence[str], res: Any) -> Dict[str, Any]:
    """Build the standard result dictionary for one fitted model."""
    se = _standard_errors(res)
    values = {n: float(v) for n, v in zip(names, res.x)}
    errors = {n: float(e) for n, e in zip(names, se)}
    relative = {n: (errors[n] / values[n] if values[n] != 0 else float("nan")) for n in names}
    return {
        "model": model,
        "parameters": values,
        "std_errors": errors,
        "relative_errors": relative,
        "rmse": float(np.sqrt(np.mean(res.fun ** 2))),
        "cost": float(res.cost),
        "success": bool(res.success),
        "message": str(res.message),
        "n_observations": int(res.fun.size),
    }


def fit_si(observed_i: Any, susceptible0: float, infected0: float,
           starts: Optional[Sequence[Sequence[float]]] = None) -> Dict[str, Any]:
    """Fit the combined SI rate beta*r to observed infectious counts.

    Raises:
        ValueError: on invalid input; RuntimeError if fitting fails entirely.
    """
    i_obs = _validate_series("I", observed_i)
    pool = float(susceptible0) + float(infected0)
    if pool <= 0:
        raise ValueError("S0 + I0 must be positive for the SI fit")
    t = np.arange(i_obs.size, dtype=float)

    def residual(p: np.ndarray) -> np.ndarray:
        y = _simulate(_rhs_si, [susceptible0, infected0], t, (float(p[0]), pool))
        if y is None:
            return np.full(i_obs.size, PENALTY)
        return y[1] - i_obs

    res = _run_least_squares(residual, [1e-6], [10.0], starts or [[0.05], [0.2], [0.8]])
    return _package("SI", ["beta_r"], res)


def fit_sir(observed_i: Any, observed_r: Any, population: float, infected0: float,
            recovered0: float, starts: Optional[Sequence[Sequence[float]]] = None) -> Dict[str, Any]:
    """Fit beta and gamma of the SIR model to observed I and R."""
    i_obs = _validate_series("I", observed_i)
    r_obs = _validate_series("R", observed_r)
    if i_obs.size != r_obs.size:
        raise ValueError("I and R series must have the same length")
    if not population > 0:
        raise ValueError("population must be positive")
    s0 = population - infected0 - recovered0
    t = np.arange(i_obs.size, dtype=float)

    def residual(p: np.ndarray) -> np.ndarray:
        y = _simulate(_rhs_sir, [s0, infected0, recovered0], t,
                      (float(p[0]), float(p[1]), population))
        if y is None:
            return np.full(2 * i_obs.size, PENALTY)
        return np.concatenate([y[1] - i_obs, y[2] - r_obs])

    res = _run_least_squares(residual, [1e-6, 1e-6], [10.0, 5.0],
                             starts or [[0.2, 0.1], [0.5, 0.2], [1.0, 0.3]])
    return _package("SIR", ["beta", "gamma"], res)


def fit_seir(observed_i: Any, observed_r: Any, population: float, exposed0: float,
             infected0: float, recovered0: float,
             starts: Optional[Sequence[Sequence[float]]] = None) -> Dict[str, Any]:
    """Fit beta, sigma and gamma of the SEIR model to observed I and R.

    Exposed counts are not observed directly, so the fit uses I and R only.
    """
    i_obs = _validate_series("I", observed_i)
    r_obs = _validate_series("R", observed_r)
    if i_obs.size != r_obs.size:
        raise ValueError("I and R series must have the same length")
    if not population > 0:
        raise ValueError("population must be positive")
    s0 = population - exposed0 - infected0 - recovered0
    t = np.arange(i_obs.size, dtype=float)

    def residual(p: np.ndarray) -> np.ndarray:
        y = _simulate(_rhs_seir, [s0, exposed0, infected0, recovered0], t,
                      (float(p[0]), float(p[1]), float(p[2]), population))
        if y is None:
            return np.full(2 * i_obs.size, PENALTY)
        return np.concatenate([y[2] - i_obs, y[3] - r_obs])

    res = _run_least_squares(residual, [1e-6, 1e-6, 1e-6], [10.0, 5.0, 5.0],
                             starts or [[0.3, 0.2, 0.1], [0.6, 0.3, 0.15], [1.0, 0.5, 0.2]])
    return _package("SEIR", ["beta", "sigma", "gamma"], res)


def estimate_all(observed: Mapping[str, Any], population: float) -> List[Dict[str, Any]]:
    """Fit the SI, SIR and SEIR models to observed S, E, I, R arrays.

    Models that fail to fit are logged and omitted from the returned list.

    Raises:
        ValueError: if the observed mapping lacks required keys.
    """
    for key in ("S", "E", "I", "R"):
        if key not in observed:
            raise ValueError(f"observed data is missing '{key}'")
    i_obs = np.asarray(observed["I"], dtype=float)
    r_obs = np.asarray(observed["R"], dtype=float)
    e_obs = np.asarray(observed["E"], dtype=float)
    s_obs = np.asarray(observed["S"], dtype=float)
    attempts = [
        ("SI", lambda: fit_si(i_obs, s_obs[0], i_obs[0])),
        ("SIR", lambda: fit_sir(i_obs, r_obs, population, i_obs[0], r_obs[0])),
        ("SEIR", lambda: fit_seir(i_obs, r_obs, population, e_obs[0], i_obs[0], r_obs[0])),
    ]
    results: List[Dict[str, Any]] = []
    for name, attempt in attempts:
        try:
            results.append(attempt())
        except (ValueError, RuntimeError) as exc:
            logger.error("parameter estimation for %s failed: %s", name, exc)
    return results
