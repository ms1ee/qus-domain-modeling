"""Parameter estimation (curve fitting) for the SIR and SEIR models."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Sequence, Tuple

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares, minimize

SUPPORTED_METHODS = ("least_squares", "nelder-mead")


@dataclass
class EstimationResult:
    """Fitted value and standard error of one parameter."""

    name: str
    fitted_value: float
    error: float


@dataclass
class FitResult:
    """Outcome of fitting one model to observed data."""

    model: str
    method: str
    params: Dict[str, EstimationResult]
    rmse_I: float
    rmse_R: float
    R0: float
    success: bool
    message: str
    time: np.ndarray
    trajectory: Dict[str, np.ndarray] = field(default_factory=dict)


class ParameterEstimator:
    """Fits SIR and SEIR parameters to observed active-case and removed counts."""

    def __init__(self, method: str = "least_squares", max_iterations: int = 200) -> None:
        method = str(method).lower()
        if method not in SUPPORTED_METHODS:
            raise ValueError(f"unsupported estimation method {method!r}; use {SUPPORTED_METHODS}")
        if int(max_iterations) <= 0:
            raise ValueError("max_iterations must be positive")
        self.method = method
        self.max_iterations = int(max_iterations)

    # ----- model right-hand sides (counts) ---------------------------------
    @staticmethod
    def _sir_rhs(y: Sequence[float], t: float, beta: float, gamma: float, n: float) -> List[float]:
        s, i, _ = y
        new = beta * s * i / n
        return [-new, new - gamma * i, gamma * i]

    @staticmethod
    def _seir_rhs(y: Sequence[float], t: float, beta: float, sigma: float,
                  gamma: float, n: float) -> List[float]:
        s, e, i, _ = y
        new = beta * s * i / n
        return [-new, new - sigma * e, sigma * e - gamma * i, gamma * i]

    # ----- generic machinery -----------------------------------------------
    @staticmethod
    def _simulate(rhs: Callable, y0: Sequence[float], time: np.ndarray, args: tuple) -> np.ndarray:
        return odeint(rhs, y0, time, args=args, rtol=1e-7, atol=1e-3)

    def _optimise(self, fn: Callable[[np.ndarray], np.ndarray], x0: np.ndarray,
                  lower: np.ndarray, upper: np.ndarray):
        if self.method == "least_squares":
            res = least_squares(fn, x0, bounds=(lower, upper), max_nfev=self.max_iterations)
            return res.x, res.fun, res.jac, bool(res.success), str(res.message)

        def objective(x: np.ndarray) -> float:
            return float(np.sum(fn(np.clip(x, lower, upper)) ** 2))

        res = minimize(objective, x0, method="Nelder-Mead",
                       options={"maxiter": self.max_iterations * 5, "xatol": 1e-8, "fatol": 1e-14})
        x = np.clip(res.x, lower, upper)
        return x, fn(x), None, bool(res.success), str(res.message)

    @staticmethod
    def _numerical_jacobian(fn: Callable[[np.ndarray], np.ndarray], x: np.ndarray) -> np.ndarray:
        base = fn(x)
        jac = np.empty((base.size, x.size))
        for j in range(x.size):
            step = 1e-6 * max(abs(x[j]), 1e-3)
            xp = x.copy()
            xp[j] += step
            jac[:, j] = (fn(xp) - base) / step
        return jac

    def _standard_errors(self, fn, x, resid, jac) -> np.ndarray:
        if jac is None:
            jac = self._numerical_jacobian(fn, x)
        dof = max(len(resid) - len(x), 1)
        s2 = float(np.sum(resid ** 2)) / dof
        try:
            cov = np.linalg.pinv(jac.T @ jac) * s2
            return np.sqrt(np.clip(np.diag(cov), 0.0, None))
        except np.linalg.LinAlgError:
            return np.full(len(x), np.nan)

    @staticmethod
    def _check_inputs(time, *series) -> None:
        if len(time) < 3:
            raise ValueError("at least 3 observations are required for fitting")
        for arr in series:
            if len(arr) != len(time):
                raise ValueError("observed series must have the same length as time")

    # ----- public fitting methods ------------------------------------------
    def fit_sir(self, time, I_obs, R_obs, N: float) -> FitResult:
        """Fit beta and gamma of the SIR model to active cases and removed counts."""
        time = np.asarray(time, dtype=float)
        I_obs = np.asarray(I_obs, dtype=float)
        R_obs = np.asarray(R_obs, dtype=float)
        self._check_inputs(time, I_obs, R_obs)
        if N <= 0:
            raise ValueError("population N must be positive")
        i0 = max(float(I_obs[0]), 1.0)
        r0 = max(float(R_obs[0]), 0.0)
        y0 = [N - i0 - r0, i0, r0]

        def residuals(x: np.ndarray) -> np.ndarray:
            sol = self._simulate(self._sir_rhs, y0, time, (x[0], x[1], N))
            return np.nan_to_num(np.concatenate([(sol[:, 1] - I_obs) / N,
                                                 (sol[:, 2] - R_obs) / N]))

        x0 = np.array([0.3, 0.1])
        lower = np.array([1e-6, 1e-6])
        upper = np.array([5.0, 5.0])
        x, resid, jac, success, message = self._optimise(residuals, x0, lower, upper)
        se = self._standard_errors(residuals, x, resid, jac)
        sol = self._simulate(self._sir_rhs, y0, time, (x[0], x[1], N))
        beta, gamma = float(x[0]), float(x[1])
        params = {
            "beta": EstimationResult("beta", beta, float(se[0])),
            "gamma": EstimationResult("gamma", gamma, float(se[1])),
        }
        return FitResult(
            model="SIR", method=self.method, params=params,
            rmse_I=float(np.sqrt(np.mean((sol[:, 1] - I_obs) ** 2))),
            rmse_R=float(np.sqrt(np.mean((sol[:, 2] - R_obs) ** 2))),
            R0=beta / gamma if gamma > 0 else float("inf"),
            success=success, message=message, time=time,
            trajectory={"S": sol[:, 0], "I": sol[:, 1], "R": sol[:, 2]},
        )

    def fit_seir(self, time, E_obs, I_obs, R_obs, N: float) -> FitResult:
        """Fit beta, sigma and gamma of the SEIR model."""
        time = np.asarray(time, dtype=float)
        E_obs = np.asarray(E_obs, dtype=float)
        I_obs = np.asarray(I_obs, dtype=float)
        R_obs = np.asarray(R_obs, dtype=float)
        self._check_inputs(time, E_obs, I_obs, R_obs)
        if N <= 0:
            raise ValueError("population N must be positive")
        e0 = max(float(E_obs[0]), 0.0)
        i0 = max(float(I_obs[0]), 1.0)
        r0 = max(float(R_obs[0]), 0.0)
        y0 = [N - e0 - i0 - r0, e0, i0, r0]

        def residuals(x: np.ndarray) -> np.ndarray:
            sol = self._simulate(self._seir_rhs, y0, time, (x[0], x[1], x[2], N))
            return np.nan_to_num(np.concatenate([(sol[:, 2] - I_obs) / N,
                                                 (sol[:, 3] - R_obs) / N]))

        x0 = np.array([0.3, 0.2, 0.1])
        lower = np.full(3, 1e-6)
        upper = np.full(3, 5.0)
        x, resid, jac, success, message = self._optimise(residuals, x0, lower, upper)
        se = self._standard_errors(residuals, x, resid, jac)
        sol = self._simulate(self._seir_rhs, y0, time, (x[0], x[1], x[2], N))
        beta, sigma, gamma = float(x[0]), float(x[1]), float(x[2])
        params = {
            "beta": EstimationResult("beta", beta, float(se[0])),
            "sigma": EstimationResult("sigma", sigma, float(se[1])),
            "gamma": EstimationResult("gamma", gamma, float(se[2])),
        }
        return FitResult(
            model="SEIR", method=self.method, params=params,
            rmse_I=float(np.sqrt(np.mean((sol[:, 2] - I_obs) ** 2))),
            rmse_R=float(np.sqrt(np.mean((sol[:, 3] - R_obs) ** 2))),
            R0=beta / gamma if gamma > 0 else float("inf"),
            success=success, message=message, time=time,
            trajectory={"S": sol[:, 0], "E": sol[:, 1], "I": sol[:, 2], "R": sol[:, 3]},
        )


def format_fit_report(fits: Dict[str, FitResult]) -> List[str]:
    """Format fitted parameters, standard errors and fit statistics as text lines."""
    lines = ["Parameter estimation results", "=" * 40]
    for name, fit in fits.items():
        lines.append("")
        lines.append(f"[{name}]  method={fit.method}  observations={len(fit.time)}")
        for key, est in fit.params.items():
            lines.append(f"  {key:<8} = {est.fitted_value:.6f}  (std error {est.error:.6f})")
        r0_text = f"{fit.R0:.4f}" if np.isfinite(fit.R0) else "inf"
        lines.append(f"  R0 (beta/gamma) = {r0_text}")
        lines.append(f"  RMSE active cases I = {fit.rmse_I:.2f}")
        lines.append(f"  RMSE removed R     = {fit.rmse_R:.2f}")
        lines.append(f"  converged = {fit.success}  message: {fit.message}")
    return lines
