"""Parameter estimation for the SIR and SEIR models against observed data.

Three algorithms are supported: scipy least squares (default), Nelder-Mead and
differential evolution. Standard errors are derived from the Jacobian of the
residuals at the solution: cov = s^2 (J^T J)^+ with s^2 = SSR / (m - p).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Sequence, Tuple, Union

import numpy as np
from scipy.optimize import differential_evolution, least_squares, minimize

from models.seir_model import SEIRModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

ResidualFunction = Callable[[np.ndarray], np.ndarray]


@dataclass
class ParameterEstimate:
    """A fitted parameter with its standard error."""

    parameter_name: str
    fitted_value: float
    error: float


@dataclass
class EstimationResult:
    """Outcome of one estimation run."""

    model_name: str
    algorithm: str
    estimates: List[ParameterEstimate] = field(default_factory=list)
    ssr: float = float("nan")
    success: bool = False
    message: str = ""


class ParameterEstimator:
    """Fits model parameters by minimising residuals."""

    ALGORITHMS = ("least_squares", "nelder_mead", "differential_evolution")

    def __init__(
        self,
        algorithm: str = "least_squares",
        convergence_tolerance: float = 1e-8,
        max_iterations: int = 500,
    ) -> None:
        if algorithm not in self.ALGORITHMS:
            raise ValueError(f"unknown algorithm {algorithm!r}; choose from {self.ALGORITHMS}")
        if convergence_tolerance <= 0:
            raise ValueError("convergence_tolerance must be positive")
        if max_iterations <= 0:
            raise ValueError("max_iterations must be positive")
        self.algorithm = algorithm
        self.convergence_tolerance = float(convergence_tolerance)
        self.max_iterations = int(max_iterations)

    def fit(
        self,
        residual_fn: ResidualFunction,
        initial_guess: Sequence[float],
        bounds: Sequence[Tuple[float, float]],
        names: Sequence[str],
        model_name: str = "model",
    ) -> EstimationResult:
        """Estimate parameters and their standard errors."""
        x0 = np.asarray(initial_guess, dtype=float)
        lower = np.array([b[0] for b in bounds], dtype=float)
        upper = np.array([b[1] for b in bounds], dtype=float)
        if x0.shape != lower.shape or len(names) != x0.size:
            raise ValueError("initial guess, bounds and names must have the same length")
        if np.any(x0 < lower) or np.any(x0 > upper):
            raise ValueError("initial guess lies outside the parameter bounds")

        tol = self.convergence_tolerance
        success = True
        message = ""
        try:
            if self.algorithm == "least_squares":
                solution = least_squares(
                    residual_fn,
                    x0,
                    bounds=(lower, upper),
                    xtol=tol,
                    ftol=tol,
                    gtol=tol,
                    max_nfev=self.max_iterations,
                )
                x = solution.x
                success, message = bool(solution.success), str(solution.message)
            elif self.algorithm == "nelder_mead":
                def objective(p: np.ndarray) -> float:
                    r = residual_fn(p)
                    return float(np.dot(r, r))

                solution = minimize(
                    objective,
                    x0,
                    method="Nelder-Mead",
                    bounds=list(zip(lower, upper)),
                    options={"maxiter": self.max_iterations, "xatol": tol, "fatol": tol},
                )
                x = solution.x
                success, message = bool(solution.success), str(solution.message)
            else:
                def objective_de(p: np.ndarray) -> float:
                    r = residual_fn(p)
                    return float(np.dot(r, r))

                solution = differential_evolution(
                    objective_de,
                    bounds=list(zip(lower, upper)),
                    maxiter=self.max_iterations,
                    tol=tol,
                    seed=0,
                    polish=True,
                )
                x = solution.x
                success, message = bool(solution.success), str(solution.message)
        except (ValueError, FloatingPointError, np.linalg.LinAlgError) as exc:
            raise RuntimeError(f"parameter estimation for {model_name} failed: {exc}") from exc

        residual = residual_fn(x)
        ssr = float(np.dot(residual, residual))
        errors = self._standard_errors(residual_fn, x, residual)
        estimates = [
            ParameterEstimate(name, float(value), float(err))
            for name, value, err in zip(names, x, errors)
        ]
        if not success:
            logger.warning("%s estimation did not report convergence: %s", model_name, message)
        return EstimationResult(model_name, self.algorithm, estimates, ssr, success, message)

    @staticmethod
    def _standard_errors(
        residual_fn: ResidualFunction, x: np.ndarray, residual: np.ndarray
    ) -> np.ndarray:
        """Estimate standard errors from a finite-difference Jacobian."""
        m, p = residual.size, x.size
        jacobian = np.empty((m, p))
        for k in range(p):
            step = 1e-6 * max(abs(x[k]), 1e-3)
            x_plus = x.copy()
            x_minus = x.copy()
            x_plus[k] += step
            x_minus[k] -= step
            jacobian[:, k] = (residual_fn(x_plus) - residual_fn(x_minus)) / (2.0 * step)
        dof = max(m - p, 1)
        s2 = float(np.dot(residual, residual)) / dof
        covariance = s2 * np.linalg.pinv(jacobian.T @ jacobian)
        return np.sqrt(np.maximum(np.diag(covariance), 0.0))


def estimate_sir(
    observed_I: Sequence[float],
    observed_R: Sequence[float],
    population: float,
    estimator: ParameterEstimator,
    initial_guess: Sequence[float] = (0.2, 0.1),
) -> Tuple[EstimationResult, dict]:
    """Fit beta and gamma of the SIR model to daily I and R observations.

    Returns:
        The estimation result and the SIR simulation at the fitted parameters.
    """
    i_obs = np.asarray(observed_I, dtype=float)
    r_obs = np.asarray(observed_R, dtype=float)
    if i_obs.size != r_obs.size or i_obs.size < 3:
        raise ValueError("observations must have equal length of at least 3 days")
    days = i_obs.size - 1
    i0 = max(float(i_obs[0]), 1.0)
    r0 = max(float(r_obs[0]), 0.0)
    s0 = float(population) - i0 - r0
    if s0 < 0:
        raise ValueError("initial observations exceed the population")

    def simulate(params: np.ndarray) -> dict:
        beta, gamma = float(params[0]), float(params[1])
        model = SIRModel(
            {"N": population, "beta": beta, "gamma": gamma, "S0": s0, "I0": i0, "R0": r0,
             "days": days, "dt": 1.0}
        )
        return model.run_simulation()

    def residuals(params: np.ndarray) -> np.ndarray:
        try:
            sim = simulate(params)
        except ValueError:
            return np.full(2 * (days + 1), 1.0e3)
        return np.concatenate([(sim["I"] - i_obs) / population, (sim["R"] - r_obs) / population])

    result = estimator.fit(
        residuals,
        initial_guess,
        bounds=[(1e-4, 10.0), (1e-4, 10.0)],
        names=["beta", "gamma"],
        model_name="SIR",
    )
    fitted = simulate(np.array([e.fitted_value for e in result.estimates]))
    return result, fitted


def estimate_seir(
    observed_I: Sequence[float],
    observed_R: Sequence[float],
    observed_E: Sequence[float],
    population: float,
    estimator: ParameterEstimator,
    initial_guess: Sequence[float] = (0.3, 0.2, 0.1),
) -> Tuple[EstimationResult, dict]:
    """Fit beta, sigma and gamma of the SEIR model to daily I and R observations.

    The exposed series is used only to initialise E(0); it is not fitted.
    """
    i_obs = np.asarray(observed_I, dtype=float)
    r_obs = np.asarray(observed_R, dtype=float)
    e_obs = np.asarray(observed_E, dtype=float)
    if not (i_obs.size == r_obs.size == e_obs.size) or i_obs.size < 3:
        raise ValueError("observations must have equal length of at least 3 days")
    days = i_obs.size - 1
    e0 = max(float(e_obs[0]), 0.0)
    i0 = max(float(i_obs[0]), 1.0)
    r0 = max(float(r_obs[0]), 0.0)
    s0 = float(population) - e0 - i0 - r0
    if s0 < 0:
        raise ValueError("initial observations exceed the population")

    def simulate(params: np.ndarray) -> dict:
        beta, sigma, gamma = (float(v) for v in params)
        model = SEIRModel(
            {"N": population, "beta": beta, "sigma": sigma, "gamma": gamma, "S0": s0,
             "E0": e0, "I0": i0, "R0": r0, "days": days, "dt": 1.0}
        )
        return model.run_simulation()

    def residuals(params: np.ndarray) -> np.ndarray:
        try:
            sim = simulate(params)
        except ValueError:
            return np.full(2 * (days + 1), 1.0e3)
        return np.concatenate([(sim["I"] - i_obs) / population, (sim["R"] - r_obs) / population])

    result = estimator.fit(
        residuals,
        initial_guess,
        bounds=[(1e-4, 10.0), (1e-3, 5.0), (1e-4, 10.0)],
        names=["beta", "sigma", "gamma"],
        model_name="SEIR",
    )
    fitted = simulate(np.array([e.fitted_value for e in result.estimates]))
    return result, fitted


def write_estimation_report(
    path: Union[str, Path],
    results: Sequence[EstimationResult],
    notes: Sequence[str] = (),
) -> Path:
    """Write fitted values, standard errors and derived quantities to a text file."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Parameter estimation results", "=" * 40]
    for result in results:
        lines.append(f"Model: {result.model_name}")
        lines.append(f"Algorithm: {result.algorithm}")
        lines.append(f"Converged: {result.success} ({result.message})")
        lines.append(f"Sum of squared residuals (normalised): {result.ssr:.6e}")
        for est in result.estimates:
            lines.append(
                f"  {est.parameter_name} = {est.fitted_value:.6f} +/- {est.error:.6f}"
            )
        values = {e.parameter_name: e.fitted_value for e in result.estimates}
        if "beta" in values and "gamma" in values and values["gamma"] > 0:
            lines.append(f"  R0 (beta/gamma) = {values['beta'] / values['gamma']:.4f}")
        lines.append("")
    if notes:
        lines.append("Data validation notes")
        lines.extend(f"  {note}" for note in notes)
    try:
        file_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError as exc:
        raise OSError(f"cannot write estimation report {file_path}: {exc}") from exc
    return file_path
