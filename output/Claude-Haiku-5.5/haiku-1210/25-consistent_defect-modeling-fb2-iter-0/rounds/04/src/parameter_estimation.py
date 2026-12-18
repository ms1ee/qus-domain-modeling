"""Parameter estimation for SIR and SEIR models fitted to observed data.

Observed infectious (I) and removed (R) series are fitted with
scipy.optimize.least_squares or Nelder-Mead. Standard errors come from the
Gauss-Newton covariance estimate using a numerical Jacobian.
"""

import logging
import math
import os
from dataclasses import dataclass
from typing import Dict, List, Tuple

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares, minimize

logger = logging.getLogger(__name__)


@dataclass
class ParameterEstimate:
    """A fitted parameter with its estimated standard error."""
    parameterName: str
    fittedValue: float
    estimationError: float


def simulate_sir(beta: float, gamma: float, population: float, i0: float, r0: float,
                 t_eval: np.ndarray) -> np.ndarray:
    """Integrate SIR and return a 3 x n array [S, I, R] at t_eval."""
    t_eval = np.asarray(t_eval, dtype=float)
    s0 = population - i0 - r0

    def rhs(_t, y):
        s_val, i_val, _r = y
        infection = beta * s_val * i_val / population
        return [-infection, infection - gamma * i_val, gamma * i_val]

    sol = solve_ivp(rhs, (float(t_eval[0]), float(t_eval[-1])), [s0, i0, r0],
                    t_eval=t_eval, method="LSODA", rtol=1e-6, atol=1e-3)
    if not sol.success or sol.y.shape[1] != len(t_eval):
        raise RuntimeError(f"SIR integration failed: {sol.message}")
    return sol.y


def simulate_seir(beta: float, sigma: float, gamma: float, population: float,
                  e0: float, i0: float, r0: float, t_eval: np.ndarray) -> np.ndarray:
    """Integrate SEIR and return a 4 x n array [S, E, I, R] at t_eval."""
    t_eval = np.asarray(t_eval, dtype=float)
    s0 = population - e0 - i0 - r0

    def rhs(_t, y):
        s_val, e_val, i_val, _r = y
        infection = beta * s_val * i_val / population
        return [-infection, infection - sigma * e_val,
                sigma * e_val - gamma * i_val, gamma * i_val]

    sol = solve_ivp(rhs, (float(t_eval[0]), float(t_eval[-1])), [s0, e0, i0, r0],
                    t_eval=t_eval, method="LSODA", rtol=1e-6, atol=1e-3)
    if not sol.success or sol.y.shape[1] != len(t_eval):
        raise RuntimeError(f"SEIR integration failed: {sol.message}")
    return sol.y


class ParameterEstimator:
    """Fits SIR or SEIR parameters to observed infectious and removed counts."""

    ALGORITHMS = ("least_squares", "nelder-mead")

    def __init__(self, algorithm: str = "least_squares", max_iterations: int = 200):
        if algorithm not in self.ALGORITHMS:
            raise ValueError(f"algorithm must be one of {self.ALGORITHMS}, got {algorithm!r}")
        if isinstance(max_iterations, bool) or not isinstance(max_iterations, int) \
                or max_iterations <= 0:
            raise ValueError("max_iterations must be a positive integer")
        self.algorithm = algorithm
        self.maxIterations = max_iterations
        self.last_rmse: float = float("nan")

    @staticmethod
    def _prepare(infected, removed, population):
        i_obs = np.asarray(infected, dtype=float)
        r_obs = np.asarray(removed, dtype=float)
        if i_obs.shape != r_obs.shape or i_obs.ndim != 1:
            raise ValueError("infected and removed must be 1-D arrays of equal length")
        if len(i_obs) < 4:
            raise ValueError("at least 4 observations are required for estimation")
        if not np.all(np.isfinite(i_obs)) or not np.all(np.isfinite(r_obs)):
            raise ValueError("observations contain non-finite values")
        if population <= 0:
            raise ValueError("population must be positive")
        t = np.arange(len(i_obs), dtype=float)
        scale = max(float(np.max(i_obs)), float(np.max(r_obs)), 1.0)
        return t, i_obs, r_obs, scale

    def fit_sir(self, infected, removed, population: float) -> List[ParameterEstimate]:
        """Estimate beta and gamma of the SIR model."""
        t, i_obs, r_obs, scale = self._prepare(infected, removed, population)
        i0, r0 = float(i_obs[0]), float(r_obs[0])

        def residuals(p):
            try:
                sol = simulate_sir(p[0], p[1], population, i0, r0, t)
            except RuntimeError:
                return np.full(2 * len(t), 1e3)
            return np.concatenate([(sol[1] - i_obs) / scale, (sol[2] - r_obs) / scale])

        lower = np.array([1e-6, 1e-6])
        upper = np.array([5.0, 5.0])
        return self._fit(residuals, [0.3, 0.1], lower, upper, ["beta", "gamma"])

    def fit_seir(self, infected, removed, population: float,
                 e0: float = 0.0) -> List[ParameterEstimate]:
        """Estimate beta, sigma and gamma of the SEIR model (E0 given)."""
        t, i_obs, r_obs, scale = self._prepare(infected, removed, population)
        i0, r0 = float(i_obs[0]), float(r_obs[0])

        def residuals(p):
            try:
                sol = simulate_seir(p[0], p[1], p[2], population, e0, i0, r0, t)
            except RuntimeError:
                return np.full(2 * len(t), 1e3)
            return np.concatenate([(sol[2] - i_obs) / scale, (sol[3] - r_obs) / scale])

        lower = np.array([1e-6, 1e-6, 1e-6])
        upper = np.array([5.0, 5.0, 5.0])
        return self._fit(residuals, [0.6, 0.2, 0.1], lower, upper,
                         ["beta", "sigma", "gamma"])

    def _fit(self, residual_fn, x0, lower, upper, names) -> List[ParameterEstimate]:
        """Run the selected optimizer and compute standard errors."""
        x0 = np.clip(np.asarray(x0, dtype=float), lower, upper)
        if self.algorithm == "least_squares":
            result = least_squares(residual_fn, x0, bounds=(lower, upper),
                                   max_nfev=self.maxIterations)
            x = result.x
        else:
            def cost(p):
                res = residual_fn(np.clip(p, lower, upper))
                return float(np.dot(res, res))

            result = minimize(cost, x0, method="Nelder-Mead",
                              options={"maxiter": self.maxIterations,
                                       "xatol": 1e-8, "fatol": 1e-12})
            x = np.clip(result.x, lower, upper)
        if not result.success:
            logger.warning("parameter optimisation did not report convergence: %s",
                           result.message)
        final = residual_fn(x)
        self.last_rmse = float(np.sqrt(np.mean(final ** 2)))
        errors = self._standard_errors(residual_fn, x)
        return [ParameterEstimate(name, float(value), float(err))
                for name, value, err in zip(names, x, errors)]

    @staticmethod
    def _standard_errors(residual_fn, x: np.ndarray) -> np.ndarray:
        """Standard errors from the Gauss-Newton covariance with a numerical Jacobian."""
        base = residual_fn(x)
        n_obs, n_par = len(base), len(x)
        jac = np.zeros((n_obs, n_par))
        for j in range(n_par):
            step = 1e-6 * max(abs(x[j]), 1e-3)
            x_step = x.copy()
            x_step[j] += step
            jac[:, j] = (residual_fn(x_step) - base) / step
        dof = max(n_obs - n_par, 1)
        sigma2 = float(base @ base) / dof
        try:
            cov = sigma2 * np.linalg.pinv(jac.T @ jac)
            return np.sqrt(np.abs(np.diag(cov)))
        except np.linalg.LinAlgError:
            return np.full(n_par, math.nan)


def write_estimation_report(path: str,
                            results: Dict[str, Tuple[List[ParameterEstimate], float]],
                            notes: List[str]) -> None:
    """Write fitted parameters, standard errors and fit quality to a text file."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("Parameter estimation results\n")
        handle.write("=" * 60 + "\n")
        for model_name, (estimates, rmse) in results.items():
            handle.write(f"\nModel: {model_name}\n")
            handle.write(f"{'parameter':<12}{'fitted value':>18}{'std. error':>16}\n")
            for est in estimates:
                handle.write(f"{est.parameterName:<12}{est.fittedValue:>18.6g}"
                             f"{est.estimationError:>16.6g}\n")
            beta = next((e.fittedValue for e in estimates if e.parameterName == "beta"), None)
            gamma = next((e.fittedValue for e in estimates if e.parameterName == "gamma"), None)
            if beta is not None and gamma:
                handle.write(f"R0 (beta/gamma): {beta / gamma:.6g}\n")
            handle.write(f"normalized RMSE of fit: {rmse:.6g}\n")
        if notes:
            handle.write("\nNotes\n")
            for note in notes:
                handle.write(f"- {note}\n")
