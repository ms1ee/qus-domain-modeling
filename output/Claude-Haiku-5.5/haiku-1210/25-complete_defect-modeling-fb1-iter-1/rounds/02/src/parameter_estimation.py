"""Parameter estimation for the SIR and SEIR models fitted to observed data."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Optional, Sequence, Tuple

import numpy as np
from scipy.optimize import least_squares, minimize

from models.seir_model import SEIRModel
from models.sir_model import SIRModel

LOGGER = logging.getLogger(__name__)
SUPPORTED_METHODS = ("least_squares", "nelder_mead")


@dataclass
class EstimationResult:
    """A fitted parameter with its estimated standard error."""

    parameter_name: str
    fitted_value: float
    error: float  # standard error of the fitted value


@dataclass
class FitSummary:
    """Result of fitting one model to the observed series."""

    model_name: str
    estimates: List[EstimationResult]
    normalized_rmse: float
    converged: bool
    predicted_I: np.ndarray
    predicted_R: np.ndarray


def _prepare_observations(observed_I, observed_R) -> Tuple[np.ndarray, np.ndarray]:
    obs_i = np.asarray(observed_I, dtype=float).ravel()
    obs_r = np.asarray(observed_R, dtype=float).ravel()
    if obs_i.shape != obs_r.shape:
        raise ValueError("observed_I and observed_R must have the same length")
    if obs_i.size < 3:
        raise ValueError("at least three observations are required")
    if not (np.all(np.isfinite(obs_i)) and np.all(np.isfinite(obs_r))):
        raise ValueError("observations must be finite")
    return obs_i, obs_r


def _check_population(population) -> float:
    value = float(population)
    if not np.isfinite(value) or value <= 0:
        raise ValueError("population must be a positive number")
    return value


def _numerical_jacobian(
    func: Callable[[np.ndarray], np.ndarray],
    theta: np.ndarray,
    lower: np.ndarray,
    upper: np.ndarray,
) -> np.ndarray:
    """Central-difference Jacobian of the residual function, respecting bounds."""
    base = func(theta)
    jac = np.zeros((base.size, theta.size))
    for j in range(theta.size):
        step = 1e-6 * max(abs(theta[j]), 1e-3)
        up = theta.copy()
        down = theta.copy()
        up[j] = min(theta[j] + step, upper[j])
        down[j] = max(theta[j] - step, lower[j])
        denom = up[j] - down[j]
        if denom == 0.0:
            continue
        jac[:, j] = (func(up) - func(down)) / denom
    return jac


def _standard_errors(
    func: Callable[[np.ndarray], np.ndarray],
    theta: np.ndarray,
    lower: np.ndarray,
    upper: np.ndarray,
    residuals: np.ndarray,
) -> np.ndarray:
    """Standard errors from the Gauss-Newton covariance estimate."""
    jac = _numerical_jacobian(func, theta, lower, upper)
    dof = max(residuals.size - theta.size, 1)
    variance = float(np.sum(residuals ** 2)) / dof
    cov = variance * np.linalg.pinv(jac.T @ jac)
    return np.sqrt(np.clip(np.diag(cov), 0.0, None))


class ParameterEstimator:
    """Fits SIR and SEIR parameters by minimising the residuals of I and R.

    Supported methods: "least_squares" (trust-region reflective, bounded) and
    "nelder_mead" (simplex search on the sum of squared residuals).
    """

    def __init__(self, method: str = "least_squares", max_iterations: int = 1000, tolerance: float = 1e-8):
        if method not in SUPPORTED_METHODS:
            raise ValueError(f"method must be one of {SUPPORTED_METHODS}, got {method!r}")
        if int(max_iterations) < 1:
            raise ValueError("max_iterations must be at least 1")
        if float(tolerance) <= 0:
            raise ValueError("tolerance must be positive")
        self.method = method
        self.max_iterations = int(max_iterations)
        self.tolerance = float(tolerance)

    def _optimize(self, residuals, x0, lower, upper) -> Tuple[np.ndarray, bool]:
        tol = max(self.tolerance, 1e-12)
        if self.method == "least_squares":
            result = least_squares(
                residuals,
                x0,
                bounds=(lower, upper),
                xtol=tol,
                ftol=tol,
                gtol=tol,
                max_nfev=self.max_iterations,
            )
            return np.asarray(result.x, dtype=float), bool(result.success)

        def objective(theta: np.ndarray) -> float:
            return float(np.sum(residuals(np.clip(theta, lower, upper)) ** 2))

        result = minimize(
            objective,
            x0,
            method="Nelder-Mead",
            options={"maxiter": self.max_iterations, "xatol": tol, "fatol": tol},
        )
        return np.clip(np.asarray(result.x, dtype=float), lower, upper), bool(result.success)

    def _multi_start(self, residuals, starts, lower, upper):
        """Run the optimiser from several starting points and keep the best fit."""
        margin = 1e-9 * (upper - lower)
        best = None
        for start in starts:
            x0 = np.clip(np.asarray(start, dtype=float), lower + margin, upper - margin)
            theta, converged = self._optimize(residuals, x0, lower, upper)
            res = residuals(theta)
            cost = float(np.sum(res ** 2))
            if not converged:
                LOGGER.warning("Optimiser did not report convergence from start %s", start)
            if best is None or cost < best[0]:
                best = (cost, theta, res, converged)
        if best is None:
            raise ValueError("at least one starting point is required")
        return best[1], best[2], best[3]

    def fit_sir(
        self,
        observed_I,
        observed_R,
        population,
        initial_guesses: Optional[Sequence[Tuple[float, float]]] = None,
    ) -> FitSummary:
        """Estimate beta and gamma of the SIR model from observed I and R series."""
        obs_i, obs_r = _prepare_observations(observed_I, observed_R)
        n_pop = _check_population(population)
        i0 = max(float(obs_i[0]), 1.0)
        r0 = max(float(obs_r[0]), 0.0)
        if i0 + r0 >= n_pop:
            raise ValueError("initial infectious plus recovered exceed the population")
        days = obs_i.size - 1
        scale_i = max(float(np.max(obs_i)), 1.0)
        scale_r = max(float(np.max(obs_r)), 1.0)

        def simulate(theta: np.ndarray):
            beta, gamma = theta
            model = SIRModel(
                {
                    "N": n_pop,
                    "beta": float(beta),
                    "gamma": float(gamma),
                    "S0": n_pop - i0 - r0,
                    "I0": i0,
                    "R0": r0,
                    "days": days,
                    "dt": 1.0,
                }
            )
            return model.run_simulation()

        def residuals(theta: np.ndarray) -> np.ndarray:
            out = simulate(theta)
            return np.concatenate([(out["I"] - obs_i) / scale_i, (out["R"] - obs_r) / scale_r])

        lower = np.array([1e-6, 1e-4])
        upper = np.array([5.0, 2.0])
        starts = list(initial_guesses) if initial_guesses else [(0.05, 0.1), (0.2, 0.1), (0.5, 0.3)]
        theta, res_vec, converged = self._multi_start(residuals, starts, lower, upper)
        errors = _standard_errors(residuals, theta, lower, upper, res_vec)
        out = simulate(theta)
        return FitSummary(
            model_name="SIR",
            estimates=[
                EstimationResult("beta", float(theta[0]), float(errors[0])),
                EstimationResult("gamma", float(theta[1]), float(errors[1])),
            ],
            normalized_rmse=float(np.sqrt(np.mean(res_vec ** 2))),
            converged=converged,
            predicted_I=out["I"],
            predicted_R=out["R"],
        )

    def fit_seir(
        self,
        observed_I,
        observed_R,
        population,
        initial_guesses: Optional[Sequence[Tuple[float, float, float]]] = None,
    ) -> FitSummary:
        """Estimate beta, sigma and gamma of the SEIR model from observed I and R."""
        obs_i, obs_r = _prepare_observations(observed_I, observed_R)
        n_pop = _check_population(population)
        i0 = max(float(obs_i[0]), 1.0)
        r0 = max(float(obs_r[0]), 0.0)
        if i0 + r0 >= n_pop:
            raise ValueError("initial infectious plus recovered exceed the population")
        days = obs_i.size - 1
        scale_i = max(float(np.max(obs_i)), 1.0)
        scale_r = max(float(np.max(obs_r)), 1.0)

        def simulate(theta: np.ndarray):
            beta, sigma, gamma = theta
            model = SEIRModel(
                {
                    "N": n_pop,
                    "beta": float(beta),
                    "sigma": float(sigma),
                    "gamma": float(gamma),
                    "S0": n_pop - i0 - r0,
                    "E0": 0.0,
                    "I0": i0,
                    "R0": r0,
                    "days": days,
                    "dt": 1.0,
                }
            )
            return model.run_simulation()

        def residuals(theta: np.ndarray) -> np.ndarray:
            out = simulate(theta)
            return np.concatenate([(out["I"] - obs_i) / scale_i, (out["R"] - obs_r) / scale_r])

        lower = np.array([1e-6, 1e-3, 1e-4])
        upper = np.array([5.0, 2.0, 2.0])
        starts = (
            list(initial_guesses)
            if initial_guesses
            else [(0.03, 0.1, 0.1), (0.1, 0.2, 0.05), (0.2, 0.5, 0.1)]
        )
        theta, res_vec, converged = self._multi_start(residuals, starts, lower, upper)
        errors = _standard_errors(residuals, theta, lower, upper, res_vec)
        out = simulate(theta)
        names = ("beta", "sigma", "gamma")
        return FitSummary(
            model_name="SEIR",
            estimates=[
                EstimationResult(name, float(theta[k]), float(errors[k]))
                for k, name in enumerate(names)
            ],
            normalized_rmse=float(np.sqrt(np.mean(res_vec ** 2))),
            converged=converged,
            predicted_I=out["I"],
            predicted_R=out["R"],
        )


def write_estimation_report(
    path,
    fits: Sequence[FitSummary],
    population: float,
    method: str,
    max_iterations: int,
    tolerance: float,
) -> Path:
    """Write fitted values, standard errors and fit quality to a text file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Parameter estimation results",
        "=" * 60,
        f"Population N: {population:.0f}",
        f"Estimation method: {method}",
        f"Maximum iterations: {max_iterations}",
        f"Tolerance: {tolerance:g}",
        "",
    ]
    for fit in fits:
        lines.append(f"[{fit.model_name}]")
        lines.append(f"{'parameter':<14}{'fitted_value':>18}{'standard_error':>18}")
        values = {}
        for estimate in fit.estimates:
            values[estimate.parameter_name] = estimate.fitted_value
            lines.append(
                f"{estimate.parameter_name:<14}{estimate.fitted_value:>18.6e}{estimate.error:>18.6e}"
            )
        if values.get("gamma", 0.0) > 0 and "beta" in values:
            lines.append(
                f"basic_reproduction_number (beta/gamma): {values['beta'] / values['gamma']:.4f}"
            )
        lines.append(f"normalized_rmse: {fit.normalized_rmse:.6f}")
        lines.append(f"converged: {fit.converged}")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
