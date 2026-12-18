"""Least-squares parameter estimation for the SI, SIR and SEIR models.

Each model is simulated with the classes in ``models`` and fitted to the
daily compartments derived from the Hubei data. Standard errors come from the
Gauss-Newton covariance estimate  s^2 (J^T J)^+ at the optimum.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Dict, List, Mapping, Sequence, Tuple

import numpy as np
from scipy.optimize import least_squares

from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel

LOGGER = logging.getLogger(__name__)

SI_CONTACT_RATE = 10.0
SUPPORTED_METHODS = ("least_squares",)
FITTED_MODELS = ("SI", "SIR", "SEIR")


@dataclass
class ParameterEstimationResult:
    """A fitted parameter with its standard error."""

    parameter_name: str
    fitted_value: float
    error: float
    model_name: str = ""


@dataclass
class FitOutcome:
    """Result of fitting one model to data."""

    model_name: str
    parameters: Dict[str, float]
    results: List[ParameterEstimationResult] = field(default_factory=list)
    rmse: float = float("nan")
    converged: bool = False
    message: str = ""


def simulate_model(model_name: str, parameters: Mapping[str, float],
                   population: float, initial: Mapping[str, float],
                   days: int, dt: float = 0.5) -> Dict[str, np.ndarray]:
    """Simulate SI, SIR or SEIR with given parameters and initial state.

    Args:
        model_name: "SI", "SIR" or "SEIR".
        parameters: fitted rates (beta, gamma, sigma as applicable).
        population: total population N.
        initial: dict with "I0" and optionally "R0", "E0".
        days: number of simulated days.
        dt: integration step.

    Returns:
        dict of numpy arrays from the model's run_simulation().
    """
    n = int(round(float(population)))
    i0 = float(initial["I0"])
    r0 = float(initial.get("R0", 0.0))
    e0 = float(initial.get("E0", 0.0))
    if model_name == "SI":
        config = {"N": n, "beta": parameters["beta"], "r": SI_CONTACT_RATE,
                  "S0": n - i0, "I0": i0, "days": days, "dt": dt}
        return SIModel(config).run_simulation()
    if model_name == "SIR":
        config = {"N": n, "beta": parameters["beta"], "gamma": parameters["gamma"],
                  "S0": n - i0 - r0, "I0": i0, "R0": r0, "days": days, "dt": dt}
        return SIRModel(config).run_simulation()
    if model_name == "SEIR":
        config = {"N": n, "beta": parameters["beta"], "sigma": parameters["sigma"],
                  "gamma": parameters["gamma"], "S0": n - e0 - i0 - r0,
                  "E0": e0, "I0": i0, "R0": r0, "days": days, "dt": dt}
        return SEIRModel(config).run_simulation()
    raise ValueError(f"unknown model {model_name!r}")


def _require_series(observed: Mapping[str, object], key: str) -> np.ndarray:
    if key not in observed:
        raise ValueError(f"observed data lacks '{key}'")
    values = np.asarray(observed[key], dtype=float)
    if values.ndim != 1 or values.size < 3:
        raise ValueError(f"observed '{key}' must be a 1-D series with >= 3 points")
    if not np.all(np.isfinite(values)):
        raise ValueError(f"observed '{key}' contains non-finite values")
    return values


def _check_population(population: float) -> int:
    if population is None or float(population) <= 0:
        raise ValueError("population must be positive")
    return int(round(float(population)))


def _standard_errors(jacobian: np.ndarray, residuals: np.ndarray,
                     n_params: int) -> Tuple[np.ndarray, np.ndarray]:
    """Standard errors and covariance from the Gauss-Newton approximation."""
    dof = max(residuals.size - n_params, 1)
    sigma2 = float(np.dot(residuals, residuals)) / dof
    covariance = np.linalg.pinv(jacobian.T @ jacobian) * sigma2
    errors = np.sqrt(np.clip(np.diag(covariance), 0.0, None))
    return errors, covariance


class ParameterEstimator:
    """Fits epidemic models to observed daily compartments.

    Attributes:
        method: optimisation method (only "least_squares").
        max_iterations: maximum function evaluations for the optimiser.
        tolerance: convergence tolerance (xtol, ftol and gtol).
        dt: integration step used when simulating candidate parameters.
    """

    def __init__(self, method: str = "least_squares", max_iterations: int = 500,
                 tolerance: float = 1e-8, dt: float = 0.5) -> None:
        if method not in SUPPORTED_METHODS:
            raise ValueError(f"unsupported method {method!r}")
        if int(max_iterations) < 1:
            raise ValueError("max_iterations must be >= 1")
        if float(tolerance) <= 0:
            raise ValueError("tolerance must be positive")
        if not 0 < float(dt) <= 1:
            raise ValueError("dt must be in (0, 1]")
        self.method = method
        self.max_iterations = int(max_iterations)
        self.tolerance = float(tolerance)
        self.dt = float(dt)

    def _fit_model(self, model_name: str, names: Sequence[str],
                   x0: Sequence[float], lower: Sequence[float],
                   upper: Sequence[float], observed_map: Dict[str, np.ndarray],
                   population: float, initial: Dict[str, float]):
        n = _check_population(population)
        lengths = {arr.size for arr in observed_map.values()}
        if len(lengths) != 1:
            raise ValueError("observed series must have equal lengths")
        days = lengths.pop() - 1
        scales = {key: max(float(np.max(np.abs(values))), 1.0)
                  for key, values in observed_map.items()}

        def to_params(x: np.ndarray) -> Dict[str, float]:
            return {name: float(value) for name, value in zip(names, x)}

        def residuals(x: np.ndarray) -> np.ndarray:
            sim = simulate_model(model_name, to_params(x), n, initial, days, self.dt)
            return np.concatenate([(sim[key] - values) / scales[key]
                                   for key, values in observed_map.items()])

        solution = least_squares(
            residuals, np.asarray(x0, dtype=float),
            bounds=(np.asarray(lower, dtype=float), np.asarray(upper, dtype=float)),
            method="trf", max_nfev=self.max_iterations,
            xtol=self.tolerance, ftol=self.tolerance, gtol=self.tolerance,
        )
        params = to_params(solution.x)
        errors, covariance = _standard_errors(solution.jac, solution.fun, len(names))
        sim = simulate_model(model_name, params, n, initial, days, self.dt)
        rmse = float(np.sqrt(np.mean((sim["I"] - observed_map["I"]) ** 2)))
        results = [
            ParameterEstimationResult(name, params[name], float(errors[i]), model_name)
            for i, name in enumerate(names)
        ]
        outcome = FitOutcome(model_name=model_name, parameters=params,
                             results=results, rmse=rmse,
                             converged=bool(solution.success),
                             message=str(solution.message))
        return outcome, covariance

    @staticmethod
    def _add_r0(outcome: FitOutcome, covariance: np.ndarray,
                beta_index: int, gamma_index: int) -> None:
        """Append R0 = beta/gamma with a delta-method standard error."""
        beta = outcome.parameters["beta"]
        gamma = outcome.parameters["gamma"]
        if gamma <= 0:
            return
        gradient = np.zeros(covariance.shape[0])
        gradient[beta_index] = 1.0 / gamma
        gradient[gamma_index] = -beta / gamma ** 2
        variance = float(gradient @ covariance @ gradient)
        error = math.sqrt(max(variance, 0.0))
        outcome.results.append(
            ParameterEstimationResult("R0", beta / gamma, error, outcome.model_name))

    def fit_si(self, observed: Mapping[str, object], population: float) -> FitOutcome:
        """Fit the SI transmission rate beta (contact rate fixed at 10)."""
        infected = _require_series(observed, "I")
        outcome, _ = self._fit_model(
            "SI", ["beta"], [0.01], [1e-8], [0.2],
            {"I": infected}, population, {"I0": infected[0]})
        return outcome

    def fit_sir(self, observed: Mapping[str, object], population: float) -> FitOutcome:
        """Fit beta and gamma of the SIR model to infectious and recovered data."""
        infected = _require_series(observed, "I")
        recovered = _require_series(observed, "R")
        outcome, covariance = self._fit_model(
            "SIR", ["beta", "gamma"], [0.2, 0.1], [1e-8, 1e-8], [2.0, 2.0],
            {"I": infected, "R": recovered}, population,
            {"I0": infected[0], "R0": recovered[0]})
        self._add_r0(outcome, covariance, 0, 1)
        return outcome

    def fit_seir(self, observed: Mapping[str, object], population: float) -> FitOutcome:
        """Fit beta, sigma and gamma of the SEIR model to E, I and R data."""
        exposed = _require_series(observed, "E")
        infected = _require_series(observed, "I")
        recovered = _require_series(observed, "R")
        outcome, covariance = self._fit_model(
            "SEIR", ["beta", "sigma", "gamma"], [0.2, 0.2, 0.1],
            [1e-8, 1e-8, 1e-8], [2.0, 2.0, 2.0],
            {"E": exposed, "I": infected, "R": recovered}, population,
            {"E0": exposed[0], "I0": infected[0], "R0": recovered[0]})
        self._add_r0(outcome, covariance, 0, 2)
        return outcome

    def fit(self, model_name: str, observed: Mapping[str, object],
            population: float) -> FitOutcome:
        """Dispatch to the fitting routine of ``model_name``."""
        if model_name == "SI":
            return self.fit_si(observed, population)
        if model_name == "SIR":
            return self.fit_sir(observed, population)
        if model_name == "SEIR":
            return self.fit_seir(observed, population)
        raise ValueError(f"unknown model {model_name!r}")

    def fit_all(self, observed: Mapping[str, object],
                population: float) -> Dict[str, FitOutcome]:
        """Fit SI, SIR and SEIR; failures are logged and skipped."""
        fits: Dict[str, FitOutcome] = {}
        for name in FITTED_MODELS:
            try:
                fits[name] = self.fit(name, observed, population)
                LOGGER.info("fitted %s (RMSE %.2f)", name, fits[name].rmse)
            except (ValueError, RuntimeError, np.linalg.LinAlgError) as exc:
                LOGGER.error("fitting %s failed: %s", name, exc)
        return fits
