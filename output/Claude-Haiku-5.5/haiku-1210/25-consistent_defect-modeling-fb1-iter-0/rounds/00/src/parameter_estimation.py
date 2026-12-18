"""Least-squares parameter estimation for SIR and SEIR models fitted to observed data."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

LOGGER = logging.getLogger(__name__)
PENALTY = 1e3


@dataclass
class EstimationResult:
    """A fitted parameter (or derived quantity) with its error measure."""

    parameter_name: str
    fitted_value: float
    error: float
    error_metric: str = "standard_error"


def _sir_rhs(beta: float, gamma: float, population: float) -> Callable:
    """Build the SIR right-hand side for fixed parameters."""
    def rhs(_t, y):
        s, i, _r = y
        infection = beta * s * i / population
        return np.array([-infection, infection - gamma * i, gamma * i])
    return rhs


def _seir_rhs(beta_eff: float, sigma: float, gamma: float, population: float) -> Callable:
    """Build the SEIR right-hand side for fixed parameters (beta_eff = beta * r)."""
    def rhs(_t, y):
        s, e, i, _r = y
        infection = beta_eff * s * i / population
        return np.array([-infection, infection - sigma * e, sigma * e - gamma * i, gamma * i])
    return rhs


def _as_series(values: Sequence[float]) -> np.ndarray:
    """Convert to a 1-D float array and reject non-finite entries."""
    array = np.asarray(values, dtype=float).ravel()
    if array.size == 0 or not np.all(np.isfinite(array)):
        raise ValueError("observed series must be non-empty and finite")
    return array


def _standard_errors(jac: Optional[np.ndarray], residuals: np.ndarray,
                     n_params: int) -> np.ndarray:
    """Approximate standard errors from the Gauss-Newton covariance estimate."""
    if jac is None:
        return np.full(n_params, np.nan)
    dof = max(len(residuals) - n_params, 1)
    s2 = float(np.sum(residuals ** 2)) / dof
    try:
        cov = np.linalg.pinv(jac.T @ jac) * s2
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except (np.linalg.LinAlgError, ValueError):
        return np.full(n_params, np.nan)


def results_to_dict(results: Sequence[EstimationResult]) -> Dict[str, float]:
    """Return {parameter_name: fitted_value} for a list of estimation results."""
    return {r.parameter_name: r.fitted_value for r in results}


class ParameterEstimator:
    """Fit SIR and SEIR parameters with bounded nonlinear least squares."""

    def __init__(self, method: str = "least_squares", tolerance: float = 1e-8,
                 max_iterations: int = 200) -> None:
        if method != "least_squares":
            raise ValueError(f"unsupported estimation method '{method}'")
        if tolerance <= 0 or max_iterations <= 0:
            raise ValueError("tolerance and max_iterations must be positive")
        self.method = method
        self.tolerance = float(tolerance)
        self.max_iterations = int(max_iterations)

    def _simulate(self, rhs: Callable, y0: Sequence[float], t_eval: np.ndarray) -> Optional[np.ndarray]:
        """Integrate an ODE on the observation grid; returns None on failure."""
        try:
            sol = solve_ivp(rhs, (t_eval[0], t_eval[-1]), y0, t_eval=t_eval,
                            method="LSODA", rtol=1e-6, atol=1e-6)
        except Exception:  # solver failures are treated as a penalised fit
            return None
        if not sol.success or sol.y.shape[1] != len(t_eval) or not np.all(np.isfinite(sol.y)):
            return None
        return sol.y

    def _optimise(self, residual_fn: Callable, x0, lower, upper):
        """Run the bounded least-squares solver with the configured tolerances."""
        return least_squares(residual_fn, np.asarray(x0, dtype=float),
                             bounds=(np.asarray(lower, dtype=float), np.asarray(upper, dtype=float)),
                             xtol=self.tolerance, ftol=self.tolerance, gtol=self.tolerance,
                             max_nfev=self.max_iterations)

    @staticmethod
    def _failed(names: Sequence[str]) -> List[EstimationResult]:
        """Return NaN results when the estimation cannot be completed."""
        return [EstimationResult(name, float("nan"), float("nan"), "n/a") for name in names]

    def fit_sir(self, observed_I, observed_R, population: float) -> List[EstimationResult]:
        """Estimate beta and gamma from daily active infections I and recovered R."""
        I_obs = _as_series(observed_I)
        R_obs = _as_series(observed_R)
        if len(I_obs) != len(R_obs) or len(I_obs) < 3:
            raise ValueError("observed I and R must have equal length of at least 3")
        if population <= 0:
            raise ValueError("population must be positive")
        t = np.arange(len(I_obs), dtype=float)
        I0 = max(float(I_obs[0]), 1.0)
        R0 = max(float(R_obs[0]), 0.0)
        S0 = float(population) - I0 - R0
        if S0 <= 0:
            raise ValueError("initial susceptible population must be positive")
        scale_I = max(float(np.max(np.abs(I_obs))), 1.0)
        scale_R = max(float(np.max(np.abs(R_obs))), 1.0)

        def simulate(params):
            beta, gamma = params
            return self._simulate(_sir_rhs(beta, gamma, population), [S0, I0, R0], t)

        def residuals(params):
            y = simulate(params)
            if y is None:
                return np.full(2 * len(t), PENALTY)
            return np.concatenate([(y[1] - I_obs) / scale_I, (y[2] - R_obs) / scale_R])

        try:
            fit = self._optimise(residuals, [0.3, 0.1], [1e-4, 1e-4], [5.0, 1.0])
        except Exception as exc:
            LOGGER.error("SIR parameter fitting failed: %s", exc)
            return self._failed(["beta", "gamma", "R0_basic", "RMSE_I"])
        beta, gamma = (float(v) for v in fit.x)
        std = _standard_errors(fit.jac, fit.fun, 2)
        y = simulate(fit.x)
        rmse = float(np.sqrt(np.mean((y[1] - I_obs) ** 2))) if y is not None else float("nan")
        r0 = beta / gamma if gamma > 0 else float("inf")
        return [
            EstimationResult("beta", beta, float(std[0])),
            EstimationResult("gamma", gamma, float(std[1])),
            EstimationResult("R0_basic", r0, float("nan"), "not_applicable"),
            EstimationResult("RMSE_I", rmse, rmse, "RMSE"),
        ]

    def fit_seir(self, observed_E, observed_I, observed_R, population: float) -> List[EstimationResult]:
        """Estimate beta_eff (= beta * r), sigma and gamma from E, I and R series."""
        E_obs = _as_series(observed_E)
        I_obs = _as_series(observed_I)
        R_obs = _as_series(observed_R)
        if not (len(E_obs) == len(I_obs) == len(R_obs)) or len(I_obs) < 3:
            raise ValueError("observed E, I, R must have equal length of at least 3")
        if population <= 0:
            raise ValueError("population must be positive")
        t = np.arange(len(I_obs), dtype=float)
        E0 = max(float(E_obs[0]), 0.0)
        I0 = max(float(I_obs[0]), 1.0)
        R0 = max(float(R_obs[0]), 0.0)
        S0 = float(population) - E0 - I0 - R0
        if S0 <= 0:
            raise ValueError("initial susceptible population must be positive")
        scales = [max(float(np.max(np.abs(x))), 1.0) for x in (E_obs, I_obs, R_obs)]

        def simulate(params):
            beta_eff, sigma, gamma = params
            return self._simulate(_seir_rhs(beta_eff, sigma, gamma, population),
                                  [S0, E0, I0, R0], t)

        def residuals(params):
            y = simulate(params)
            if y is None:
                return np.full(3 * len(t), PENALTY)
            return np.concatenate([(y[1] - E_obs) / scales[0],
                                   (y[2] - I_obs) / scales[1],
                                   (y[3] - R_obs) / scales[2]])

        try:
            fit = self._optimise(residuals, [0.5, 0.2, 0.1], [1e-4, 1e-3, 1e-4], [20.0, 1.0, 1.0])
        except Exception as exc:
            LOGGER.error("SEIR parameter fitting failed: %s", exc)
            return self._failed(["beta_eff", "sigma", "gamma", "R0_basic", "RMSE_I"])
        beta_eff, sigma, gamma = (float(v) for v in fit.x)
        std = _standard_errors(fit.jac, fit.fun, 3)
        y = simulate(fit.x)
        rmse = float(np.sqrt(np.mean((y[2] - I_obs) ** 2))) if y is not None else float("nan")
        r0 = beta_eff / gamma if gamma > 0 else float("inf")
        return [
            EstimationResult("beta_eff", beta_eff, float(std[0])),
            EstimationResult("sigma", sigma, float(std[1])),
            EstimationResult("gamma", gamma, float(std[2])),
            EstimationResult("R0_basic", r0, float("nan"), "not_applicable"),
            EstimationResult("RMSE_I", rmse, rmse, "RMSE"),
        ]


def _fmt(value: float) -> str:
    """Format a float compactly for text reports."""
    return f"{value:.6g}"


def write_estimation_report(path, sir_results: Sequence[EstimationResult],
                            seir_results: Sequence[EstimationResult],
                            info: Dict[str, object]) -> Path:
    """Write fitted values and errors for both models to a text file."""
    lines = ["Parameter estimation results", "=" * 64]
    for key, value in info.items():
        lines.append(f"{key}: {value}")
    for title, results in (("SIR model (fitted to active infections I and recovered R)", sir_results),
                           ("SEIR model (fitted to exposed E, infections I and recovered R)", seir_results)):
        lines.append("")
        lines.append(title)
        lines.append(f"{'parameter':<14}{'fitted_value':>16}{'error':>16}  error_metric")
        for r in results:
            lines.append(f"{r.parameter_name:<14}{_fmt(r.fitted_value):>16}"
                         f"{_fmt(r.error):>16}  {r.error_metric}")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target
