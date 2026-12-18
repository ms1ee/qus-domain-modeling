"""Parameter estimation for the SIR and SEIR models fitted to observed data.

Least-squares fitting (scipy.optimize.least_squares with bounds) minimizes the
population-scaled residuals of the modelled infectious and recovered counts.
Standard errors come from the Gauss-Newton covariance approximation.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import numpy as np
from scipy.optimize import least_squares

from models.numerics import integrate_daily
from models.validation import is_number, safe_ratio
from io_utils import write_lines

logger = logging.getLogger(__name__)


@dataclass
class ParameterEstimate:
    """One fitted parameter with its uncertainty."""

    parameterName: str
    fittedValue: float
    estimationError: float   # standard error
    relativeError: float     # standard error / |value|


def simulate_sir(beta: float, gamma: float, N: float, S0: float, I0: float,
                 R0: float, days: int) -> np.ndarray:
    """Daily SIR trajectory with columns S, I, R (shape (days + 1, 3))."""
    def rhs(y: np.ndarray) -> np.ndarray:
        S, I, _ = y
        new = beta * S * I / N
        return np.array([-new, new - gamma * I, gamma * I])
    return integrate_daily(rhs, [S0, I0, R0], days, dt=1.0)


def simulate_seir(beta: float, sigma: float, gamma: float, N: float, S0: float,
                  E0: float, I0: float, R0: float, days: int) -> np.ndarray:
    """Daily SEIR trajectory with columns S, E, I, R (shape (days + 1, 4))."""
    def rhs(y: np.ndarray) -> np.ndarray:
        S, E, I, _ = y
        new = beta * S * I / N
        return np.array([-new, new - sigma * E, sigma * E - gamma * I, gamma * I])
    return integrate_daily(rhs, [S0, E0, I0, R0], days, dt=1.0)


class ParameterEstimator:
    """Fits SIR and SEIR parameters to observed infectious and recovered series."""

    def __init__(self, algorithm_name: str = "trf",
                 convergence_tolerance: float = 1e-8) -> None:
        """Create an estimator.

        Args:
            algorithm_name: Algorithm label stored in reports (scipy method "trf").
            convergence_tolerance: Tolerance for ftol, xtol and gtol.

        Raises:
            ValueError: If the tolerance is not positive.
        """
        if not convergence_tolerance > 0:
            raise ValueError("convergence_tolerance must be positive")
        self.algorithm_name = algorithm_name
        self.convergence_tolerance = float(convergence_tolerance)

    @staticmethod
    def _prepare(observed_I, observed_R, population) -> tuple:
        """Validate and convert the observed series."""
        I = np.asarray(observed_I, dtype=float).ravel()
        R = np.asarray(observed_R, dtype=float).ravel()
        if I.size != R.size or I.size < 3:
            raise ValueError("need at least 3 matching observations for I and R")
        if not (np.all(np.isfinite(I)) and np.all(np.isfinite(R))):
            raise ValueError("observed series contain non-finite values")
        if not is_number(population) or population <= 0:
            raise ValueError(f"population must be a positive number, got {population!r}")
        return I, R, float(population)

    @staticmethod
    def _standard_errors(result) -> np.ndarray:
        """Standard errors from the Gauss-Newton approximation of the covariance."""
        jac = result.jac
        dof = max(result.fun.size - result.x.size, 1)
        s2 = float(np.sum(result.fun ** 2)) / dof
        cov = np.linalg.pinv(jac.T @ jac) * s2
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))

    def _fit(self, residual, x0, lower, upper):
        """Run bounded least squares with the configured tolerance."""
        tol = self.convergence_tolerance
        return least_squares(residual, x0, bounds=(lower, upper), method="trf",
                             ftol=tol, xtol=tol, gtol=tol, max_nfev=5000)

    def _build_estimates(self, names, values, errors) -> List[ParameterEstimate]:
        estimates = []
        for name, value, error in zip(names, values, errors):
            rel = float(error / abs(value)) if value != 0 else float("nan")
            estimates.append(ParameterEstimate(name, float(value), float(error), rel))
        return estimates

    def fit_sir(self, observed_I, observed_R, population: float) -> Dict[str, Any]:
        """Fit beta and gamma of the SIR model.

        Args:
            observed_I: Daily infectious counts (day 0 first).
            observed_R: Daily cumulative removed counts.
            population: Total population N.

        Returns:
            Dict with keys: model, estimates (list of ParameterEstimate),
            predicted_I, predicted_R (arrays aligned with the observations),
            rmse (raw units, infectious series), success, cost.
        """
        I_obs, R_obs, N = self._prepare(observed_I, observed_R, population)
        days = I_obs.size - 1
        I0, R0 = float(I_obs[0]), float(R_obs[0])
        S0 = N - I0 - R0
        if S0 < 0:
            raise ValueError("initial observations exceed the population")
        scale_I = max(float(np.max(I_obs)), 1.0)
        scale_R = max(float(np.max(R_obs)), 1.0)

        def residual(p: np.ndarray) -> np.ndarray:
            traj = simulate_sir(p[0], p[1], N, S0, I0, R0, days)
            return np.concatenate([(traj[:, 1] - I_obs) / scale_I,
                                   (traj[:, 2] - R_obs) / scale_R])

        result = self._fit(residual, np.array([0.2, 0.1]),
                           np.array([0.0, 0.0]), np.array([5.0, 2.0]))
        errors = self._standard_errors(result)
        estimates = self._build_estimates(["beta", "gamma"], result.x, errors)
        r0 = safe_ratio(result.x[0], result.x[1])
        estimates.append(ParameterEstimate("R0", float(r0), float("nan"), float("nan")))
        predicted = simulate_sir(result.x[0], result.x[1], N, S0, I0, R0, days)
        rmse = math.sqrt(float(np.mean((predicted[:, 1] - I_obs) ** 2)))
        logger.info("SIR fit: beta=%.5f gamma=%.5f rmse=%.2f",
                    result.x[0], result.x[1], rmse)
        return {"model": "SIR", "estimates": estimates,
                "predicted_I": predicted[:, 1], "predicted_R": predicted[:, 2],
                "rmse": rmse, "success": bool(result.success),
                "cost": float(result.cost)}

    def fit_seir(self, observed_I, observed_R, population: float) -> Dict[str, Any]:
        """Fit beta, sigma and gamma of the SEIR model (E0 = 0 at day 0).

        Returns:
            Same structure as :meth:`fit_sir`.
        """
        I_obs, R_obs, N = self._prepare(observed_I, observed_R, population)
        days = I_obs.size - 1
        I0, R0, E0 = float(I_obs[0]), float(R_obs[0]), 0.0
        S0 = N - I0 - R0
        if S0 < 0:
            raise ValueError("initial observations exceed the population")
        scale_I = max(float(np.max(I_obs)), 1.0)
        scale_R = max(float(np.max(R_obs)), 1.0)

        def residual(p: np.ndarray) -> np.ndarray:
            traj = simulate_seir(p[0], p[1], p[2], N, S0, E0, I0, R0, days)
            return np.concatenate([(traj[:, 2] - I_obs) / scale_I,
                                   (traj[:, 3] - R_obs) / scale_R])

        result = self._fit(residual, np.array([0.3, 0.2, 0.1]),
                           np.array([0.0, 1e-4, 0.0]), np.array([5.0, 2.0, 2.0]))
        errors = self._standard_errors(result)
        estimates = self._build_estimates(["beta", "sigma", "gamma"], result.x, errors)
        r0 = safe_ratio(result.x[0], result.x[2])
        estimates.append(ParameterEstimate("R0", float(r0), float("nan"), float("nan")))
        predicted = simulate_seir(result.x[0], result.x[1], result.x[2],
                                  N, S0, E0, I0, R0, days)
        rmse = math.sqrt(float(np.mean((predicted[:, 2] - I_obs) ** 2)))
        logger.info("SEIR fit: beta=%.5f sigma=%.5f gamma=%.5f rmse=%.2f",
                    result.x[0], result.x[1], result.x[2], rmse)
        return {"model": "SEIR", "estimates": estimates,
                "predicted_I": predicted[:, 2], "predicted_R": predicted[:, 3],
                "rmse": rmse, "success": bool(result.success),
                "cost": float(result.cost)}


def write_estimation_report(path: str, sir_result: Optional[Dict[str, Any]],
                            seir_result: Optional[Dict[str, Any]],
                            n_days: int, source_file: Optional[str] = None,
                            algorithm: str = "trf") -> str:
    """Write output/results/parameter_estimation.txt with fitted values and errors."""
    lines = [
        "Parameter estimation results",
        "=" * 72,
        f"Source data: {source_file or 'unknown'}",
        f"Observation days: {n_days}",
        f"Fitting method: scipy.optimize.least_squares ({algorithm}) with bounds",
        "Residuals: population-scaled differences of I and R",
        "",
    ]
    for result in (sir_result, seir_result):
        if result is None:
            lines.append("(estimation unavailable)")
            lines.append("")
            continue
        lines += [
            f"Model: {result['model']}",
            f"  converged: {result['success']}",
            f"  RMSE of infectious series (raw units): {result['rmse']:.6g}",
            f"  {'parameter':<16}{'fitted value':>16}{'std. error':>16}{'relative error':>18}",
        ]
        for est in result["estimates"]:
            lines.append(f"  {est.parameterName:<16}{est.fittedValue:>16.6g}"
                         f"{est.estimationError:>16.6g}{est.relativeError:>18.6g}")
        lines.append("")
    write_lines(path, lines)
    return path
