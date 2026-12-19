"""Parameter estimation for the SIR and SEIR models fitted to processed data."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Sequence, Tuple

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares, minimize

logger = logging.getLogger(__name__)


@dataclass
class EstimationResult:
    """A fitted parameter with its standard error."""

    parameter_name: str
    fitted_value: float
    error: float


@dataclass
class EstimationOutcome:
    """Full result of one model fit."""

    model_name: str
    method: str
    results: List[EstimationResult]
    parameters: Dict[str, float]
    rmse: float
    success: bool
    initial_state: Tuple[float, ...]
    notes: List[str] = field(default_factory=list)


# ---------------------------------------------------------------- simulators
def simulate_sir(params: Dict[str, float], N: float, I0: float, R0: float,
                 t: Sequence[float]) -> Tuple[np.ndarray, np.ndarray]:
    """Integrate SIR with odeint; returns (I, R) on the time grid ``t``."""
    beta = float(params["beta"])
    gamma = float(params["gamma"])
    s0 = N - I0 - R0

    def rhs(y, _t, b, g, pop):
        s, i, r = y
        new = b * s * i / pop
        return [-new, new - g * i, g * i]

    sol = odeint(rhs, [s0, I0, R0], np.asarray(t, dtype=float), args=(beta, gamma, N))
    return sol[:, 1], sol[:, 2]


def simulate_seir(params: Dict[str, float], N: float, E0: float, I0: float,
                  R0: float, t: Sequence[float]) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Integrate SEIR with odeint; returns (E, I, R) on the time grid ``t``."""
    beta = float(params["beta"])
    sigma = float(params["sigma"])
    gamma = float(params["gamma"])
    s0 = N - E0 - I0 - R0

    def rhs(y, _t, b, sg, g, pop):
        s, e, i, r = y
        new = b * s * i / pop
        return [-new, new - sg * e, sg * e - g * i, g * i]

    sol = odeint(rhs, [s0, E0, I0, R0], np.asarray(t, dtype=float),
                 args=(beta, sigma, gamma, N))
    return sol[:, 1], sol[:, 2], sol[:, 3]


# ------------------------------------------------------------------ helpers
def _prepare_series(t, *series):
    """Validate the time axis and observation series; returns numpy arrays."""
    t_arr = np.asarray(t, dtype=float)
    if t_arr.ndim != 1 or t_arr.size < 3:
        raise ValueError("at least three observations are required")
    arrays = []
    for s in series:
        arr = np.asarray(s, dtype=float)
        if arr.shape != t_arr.shape:
            raise ValueError("observation series must match the time axis length")
        if not np.all(np.isfinite(arr)):
            raise ValueError("observation series contains non-finite values")
        arrays.append(arr)
    if np.any(np.diff(t_arr) <= 0):
        raise ValueError("time axis must be strictly increasing")
    return (t_arr, *arrays)


def _initial_rate(infectious: np.ndarray, removed: np.ndarray) -> float:
    """Rough recovery-rate guess from the growth of the removed compartment."""
    d_removed = float(np.sum(np.diff(removed)))
    denom = float(np.sum(infectious[:-1]))
    if denom <= 0.0 or d_removed <= 0.0:
        return 0.1
    return float(np.clip(d_removed / denom, 1e-3, 5.0))


def numerical_jacobian(fn: Callable[[np.ndarray], np.ndarray], x: np.ndarray,
                       rel_step: float = 1e-4) -> np.ndarray:
    """Forward-difference Jacobian of the residual function."""
    f0 = fn(x)
    jac = np.empty((f0.size, x.size))
    for j in range(x.size):
        h = rel_step * max(abs(x[j]), 1e-3)
        xp = x.copy()
        xp[j] += h
        jac[:, j] = (fn(xp) - f0) / h
    return jac


def standard_errors(jac: np.ndarray, resid: np.ndarray) -> np.ndarray:
    """Standard errors from the Gauss-Newton covariance estimate."""
    n_obs, n_par = jac.shape
    dof = max(n_obs - n_par, 1)
    s2 = float(np.sum(resid ** 2)) / dof
    try:
        cov = np.linalg.pinv(jac.T @ jac) * s2
        return np.sqrt(np.abs(np.diag(cov)))
    except np.linalg.LinAlgError:
        return np.full(n_par, np.nan)


# ---------------------------------------------------------------- estimator
class ParameterEstimator:
    """Fits SIR / SEIR parameters with least-squares and/or Nelder-Mead."""

    SUPPORTED_METHODS = ("least_squares", "nelder-mead", "best")

    def __init__(self, method: str = "best", tolerance: float = 1e-8,
                 max_iterations: int = 2000) -> None:
        if method not in self.SUPPORTED_METHODS:
            raise ValueError(f"method must be one of {self.SUPPORTED_METHODS}")
        if tolerance <= 0:
            raise ValueError("tolerance must be positive")
        if int(max_iterations) < 1:
            raise ValueError("max_iterations must be at least 1")
        self.method = method
        self.tolerance = float(tolerance)
        self.max_iterations = int(max_iterations)

    def fit_sir(self, t, I_obs, R_obs, N: float) -> EstimationOutcome:
        """Fit beta and gamma of the SIR model to active cases and removed counts."""
        t_arr, i_arr, r_arr = _prepare_series(t, I_obs, R_obs)
        if N <= 0:
            raise ValueError("N must be positive")
        i0 = max(float(i_arr[0]), 1.0)
        r0 = max(float(r_arr[0]), 0.0)
        obs = np.concatenate([i_arr, r_arr])
        scale = max(float(np.max(np.abs(obs))), 1.0)

        def simulate(p):
            i_pred, r_pred = simulate_sir({"beta": p[0], "gamma": p[1]}, N, i0, r0, t_arr)
            return np.concatenate([i_pred, r_pred])

        gamma0 = _initial_rate(i_arr, r_arr)
        x0 = np.array([min(2.0 * gamma0, 5.0), gamma0])
        lower = np.array([1e-6, 1e-6])
        upper = np.array([10.0, 10.0])
        return self._fit("SIR", ("beta", "gamma"), simulate, obs, scale,
                         x0, lower, upper, (i0, r0))

    def fit_seir(self, t, E_obs, I_obs, R_obs, N: float) -> EstimationOutcome:
        """Fit beta, sigma and gamma of SEIR to active cases and removed counts.

        E_obs supplies the initial exposed count only (it is derived data).
        """
        t_arr, e_arr, i_arr, r_arr = _prepare_series(t, E_obs, I_obs, R_obs)
        if N <= 0:
            raise ValueError("N must be positive")
        e0 = max(float(e_arr[0]), 0.0)
        i0 = max(float(i_arr[0]), 1.0)
        r0 = max(float(r_arr[0]), 0.0)
        obs = np.concatenate([i_arr, r_arr])
        scale = max(float(np.max(np.abs(obs))), 1.0)

        def simulate(p):
            _e, i_pred, r_pred = simulate_seir(
                {"beta": p[0], "sigma": p[1], "gamma": p[2]}, N, e0, i0, r0, t_arr)
            return np.concatenate([i_pred, r_pred])

        gamma0 = _initial_rate(i_arr, r_arr)
        x0 = np.array([min(2.0 * gamma0, 5.0), 0.2, gamma0])
        lower = np.array([1e-6, 1e-6, 1e-6])
        upper = np.array([10.0, 10.0, 10.0])
        return self._fit("SEIR", ("beta", "sigma", "gamma"), simulate, obs, scale,
                         x0, lower, upper, (e0, i0, r0))

    def _fit(self, model_name: str, names: Tuple[str, ...], simulate, obs: np.ndarray,
             scale: float, x0: np.ndarray, lower: np.ndarray, upper: np.ndarray,
             initial_state: Tuple[float, ...]) -> EstimationOutcome:
        """Run the selected algorithm(s), pick the best and compute errors."""
        notes: List[str] = []

        def residual(p):
            try:
                pred = simulate(p)
                if not np.all(np.isfinite(pred)):
                    raise FloatingPointError("non-finite prediction")
                return (pred - obs) / scale
            except (FloatingPointError, RuntimeError, ValueError, OverflowError):
                return np.full(obs.size, 1e3)

        def sse(p):
            return float(np.sum(residual(p) ** 2))

        x0 = np.clip(x0, lower + 1e-9, upper - 1e-9)
        candidates = []
        if self.method in ("least_squares", "best"):
            try:
                res = least_squares(residual, x0, bounds=(lower, upper),
                                    xtol=self.tolerance, ftol=self.tolerance,
                                    gtol=self.tolerance, max_nfev=self.max_iterations)
                candidates.append(("least_squares", res.x, sse(res.x), bool(res.success)))
            except Exception as exc:  # estimator failures are logged and handled
                notes.append(f"least_squares failed: {exc}")
                logger.warning("least_squares failed for %s: %s", model_name, exc)
        if self.method in ("nelder-mead", "best"):
            try:
                res = minimize(sse, x0, method="Nelder-Mead",
                               bounds=list(zip(lower, upper)),
                               options={"xatol": self.tolerance, "fatol": self.tolerance,
                                        "maxiter": self.max_iterations})
                candidates.append(("nelder-mead", res.x, float(res.fun), bool(res.success)))
            except Exception as exc:
                notes.append(f"nelder-mead failed: {exc}")
                logger.warning("Nelder-Mead failed for %s: %s", model_name, exc)
        if not candidates:
            raise RuntimeError(f"all estimation algorithms failed for {model_name}")

        method_used, best_x, _best_sse, success = min(candidates, key=lambda c: c[2])
        best_x = np.clip(best_x, lower, upper)
        resid = residual(best_x)
        jac = numerical_jacobian(residual, best_x)
        errors = standard_errors(jac, resid)
        rmse = float(np.sqrt(np.mean(resid ** 2)) * scale)
        results = [EstimationResult(n, float(v), float(e))
                   for n, v, e in zip(names, best_x, errors)]
        params = {n: float(v) for n, v in zip(names, best_x)}
        logger.info("%s fit (%s): %s, RMSE=%.3f", model_name, method_used,
                    ", ".join(f"{k}={v:.5g}" for k, v in params.items()), rmse)
        return EstimationOutcome(model_name, method_used, results, params, rmse,
                                 success, tuple(float(v) for v in initial_state), notes)
