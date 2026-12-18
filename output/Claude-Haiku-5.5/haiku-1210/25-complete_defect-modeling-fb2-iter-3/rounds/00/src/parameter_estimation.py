"""Least-squares parameter estimation for the SIR and SEIR models fitted to observed data."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares, minimize

from report import write_lines
from validation import check_integer

logger = logging.getLogger(__name__)


@dataclass
class ParameterEstimate:
    """A fitted parameter with its standard error."""

    parameter_name: str
    value: float
    error: float


@dataclass
class EstimationResult:
    """Outcome of fitting one model to the observed data."""

    model_name: str
    estimates: List[ParameterEstimate]
    rss: float
    rmse: float
    basic_reproduction_number: float
    method: str
    converged: bool

    def value_of(self, name: str) -> float:
        """Return the fitted value of the named parameter."""
        for estimate in self.estimates:
            if estimate.parameter_name == name:
                return estimate.value
        raise KeyError(name)


def initial_conditions(observed: Mapping, population: int) -> Tuple[int, int]:
    """Integer initial infectious and removed counts taken from the first observed day."""
    i0 = int(round(max(float(observed["I"][0]), 1.0)))
    r0 = int(round(max(float(observed["R"][0]), 0.0)))
    if i0 + r0 >= population:
        raise ValueError("initial infectious + removed counts exceed the population")
    return i0, r0


class ParameterEstimator:
    """Fits SIR and SEIR parameters (beta, gamma and sigma) to observed I and R series.

    Algorithm: multi-start trust-region reflective least squares, followed by a
    Nelder-Mead polish of the residual sum of squares and a final refinement that
    provides the Jacobian used for standard errors.
    """

    PARAMETER_NAMES = {"SIR": ("beta", "gamma"), "SEIR": ("beta", "sigma", "gamma")}
    LOWER = {"SIR": np.array([1e-6, 1e-6]), "SEIR": np.array([1e-6, 1e-6, 1e-6])}
    UPPER = {"SIR": np.array([5.0, 5.0]), "SEIR": np.array([5.0, 5.0, 5.0])}
    STARTS = {
        "SIR": [[0.2, 0.1], [0.5, 0.2], [1.0, 0.3]],
        "SEIR": [[0.3, 0.2, 0.1], [0.6, 0.3, 0.2], [1.0, 0.5, 0.3]],
    }

    def __init__(self, population: int, observed: Mapping) -> None:
        self.population = check_integer("population", population, minimum=2)
        if not isinstance(observed, Mapping) or "I" not in observed or "R" not in observed:
            raise ValueError("observed data must provide the arrays 'I' and 'R'")
        self.I_obs = np.asarray(observed["I"], dtype=float)
        self.R_obs = np.asarray(observed["R"], dtype=float)
        if self.I_obs.ndim != 1 or self.I_obs.shape != self.R_obs.shape:
            raise ValueError("observed I and R must be one-dimensional arrays of equal length")
        if self.I_obs.size < 3:
            raise ValueError("at least three observations are required")
        if not (np.all(np.isfinite(self.I_obs)) and np.all(np.isfinite(self.R_obs))):
            raise ValueError("observed data contain non-finite values")
        self.n = int(self.I_obs.size)
        self.t_eval = np.arange(self.n, dtype=float)
        self.i0, self.r0 = initial_conditions({"I": self.I_obs, "R": self.R_obs}, self.population)
        self.scale_I = max(float(np.max(np.abs(self.I_obs))), 1.0)
        self.scale_R = max(float(np.max(np.abs(self.R_obs))), 1.0)

    def _initial_state(self, model: str) -> List[float]:
        """Initial state vector for the requested model."""
        s0 = float(self.population - self.i0 - self.r0)
        if model == "SIR":
            return [s0, float(self.i0), float(self.r0)]
        return [s0, 0.0, float(self.i0), float(self.r0)]

    def _rhs(self, model: str, theta: np.ndarray):
        """Build the right-hand side function for solve_ivp."""
        n_pop = float(self.population)
        if model == "SIR":
            beta, gamma = theta

            def rhs(_t, y):
                s, i, _r = y
                infection = beta * s * i / n_pop
                return [-infection, infection - gamma * i, gamma * i]
        else:
            beta, sigma, gamma = theta

            def rhs(_t, y):
                s, e, i, _r = y
                infection = beta * s * i / n_pop
                return [-infection, infection - sigma * e, sigma * e - gamma * i, gamma * i]
        return rhs

    def _predict(self, model: str, theta: np.ndarray) -> Optional[np.ndarray]:
        """Integrate the model at theta; return the state matrix or None on failure."""
        try:
            solution = solve_ivp(self._rhs(model, theta), (0.0, float(self.n - 1)),
                                 self._initial_state(model), t_eval=self.t_eval,
                                 method="LSODA", rtol=1e-6, atol=1e-6)
        except (ValueError, ArithmeticError, RuntimeError):
            return None
        if not solution.success or solution.y.shape[1] != self.n:
            return None
        return solution.y

    @classmethod
    def _index(cls, model: str) -> Tuple[int, int]:
        """Row indices of I and R in the state matrix."""
        return (1, 2) if model == "SIR" else (2, 3)

    def _residuals(self, theta: np.ndarray, model: str) -> np.ndarray:
        """Scaled residuals of the infectious and removed series."""
        prediction = self._predict(model, theta)
        if prediction is None:
            return np.full(2 * self.n, 1e3)
        i_row, r_row = self._index(model)
        return np.concatenate([(prediction[i_row] - self.I_obs) / self.scale_I,
                               (prediction[r_row] - self.R_obs) / self.scale_R])

    def _rss(self, theta: np.ndarray, model: str) -> float:
        """Residual sum of squares at theta."""
        residuals = self._residuals(theta, model)
        return float(np.sum(residuals ** 2))

    def estimate(self, model: str) -> EstimationResult:
        """Fit the named model ("SIR" or "SEIR") and return the estimation result."""
        if model not in self.PARAMETER_NAMES:
            raise ValueError(f"unknown model {model!r}")
        lower, upper = self.LOWER[model], self.UPPER[model]
        margin = 1e-9
        best = None
        for start in self.STARTS[model]:
            try:
                fit = least_squares(self._residuals, np.asarray(start, dtype=float),
                                    bounds=(lower, upper), args=(model,),
                                    method="trf", max_nfev=300)
            except (ValueError, np.linalg.LinAlgError) as exc:
                logger.warning("%s start %s failed: %s", model, start, exc)
                continue
            if best is None or fit.cost < best.cost:
                best = fit
        if best is None:
            raise RuntimeError(f"all {model} least-squares starts failed")

        theta = np.clip(best.x, lower + margin, upper - margin)
        method = "multi-start trust-region reflective least squares"
        polished = minimize(lambda th: self._rss(np.clip(th, lower, upper), model),
                            theta, method="Nelder-Mead",
                            options={"xatol": 1e-9, "fatol": 1e-12, "maxiter": 2000})
        candidate = np.clip(polished.x, lower + margin, upper - margin)
        if self._rss(candidate, model) < self._rss(theta, model):
            theta = candidate
            method += " + Nelder-Mead polish"

        final = least_squares(self._residuals, theta, bounds=(lower, upper),
                              args=(model,), method="trf", max_nfev=100)
        theta = np.asarray(final.x, dtype=float)

        residuals = np.asarray(final.fun, dtype=float)
        dof = max(residuals.size - theta.size, 1)
        s2 = float(np.sum(residuals ** 2)) / dof
        try:
            covariance = np.linalg.pinv(final.jac.T @ final.jac) * s2
            errors = np.sqrt(np.clip(np.diag(covariance), 0.0, None))
        except np.linalg.LinAlgError:
            errors = np.full(theta.size, np.nan)

        prediction = self._predict(model, theta)
        if prediction is None:
            raise RuntimeError(f"final {model} prediction failed to integrate")
        i_row, _ = self._index(model)
        rmse_i = float(np.sqrt(np.mean((prediction[i_row] - self.I_obs) ** 2)))

        names = self.PARAMETER_NAMES[model]
        estimates = [ParameterEstimate(name, float(value), float(error))
                     for name, value, error in zip(names, theta, errors)]
        beta, gamma = float(theta[0]), float(theta[-1])
        return EstimationResult(
            model_name=model,
            estimates=estimates,
            rss=float(np.sum(residuals ** 2)),
            rmse=rmse_i,
            basic_reproduction_number=beta / gamma,
            method=method,
            converged=bool(final.success),
        )

    def estimate_all(self) -> Dict[str, EstimationResult]:
        """Fit both the SIR and the SEIR models."""
        return {"SIR": self.estimate("SIR"), "SEIR": self.estimate("SEIR")}


def write_estimation_report(results: Mapping[str, EstimationResult],
                            path: Union[str, Path]) -> Path:
    """Write fitted values, standard errors and fit statistics to a text file."""
    lines = [
        "Parameter estimation results",
        "=" * 60,
        "Observed data: Hubei Province COVID-19 (active infectious I, removed R).",
        "Errors are asymptotic standard errors in the scaled least-squares sense.",
        "",
    ]
    for model_name, result in results.items():
        lines.append(f"Model: {model_name}")
        lines.append(f"  Method: {result.method}")
        lines.append(f"  Converged: {result.converged}")
        for estimate in result.estimates:
            lines.append(f"  {estimate.parameter_name:<8s} = {estimate.value:.6f} "
                         f"+/- {estimate.error:.6f}")
        lines.append(f"  Basic reproduction number R0 = beta/gamma = "
                     f"{result.basic_reproduction_number:.4f}")
        lines.append(f"  Residual sum of squares (scaled) = {result.rss:.6f}")
        lines.append(f"  RMSE of infectious prediction = {result.rmse:.2f}")
        lines.append("")
    return write_lines(path, lines)


def build_sir_config(result: EstimationResult, population: int,
                     observed: Mapping, days: int) -> dict:
    """Configuration dictionary for SIRModel using the fitted parameters."""
    i0, r0 = initial_conditions(observed, population)
    return {
        "N": int(population), "beta": result.value_of("beta"), "gamma": result.value_of("gamma"),
        "S0": int(population) - i0 - r0, "I0": i0, "R0": r0,
        "days": int(days), "dt": 1.0,
    }


def build_seir_config(result: EstimationResult, population: int,
                      observed: Mapping, days: int) -> dict:
    """Configuration dictionary for SEIRModel using the fitted parameters (E0 = 0)."""
    i0, r0 = initial_conditions(observed, population)
    return {
        "N": int(population), "beta": result.value_of("beta"),
        "sigma": result.value_of("sigma"), "gamma": result.value_of("gamma"),
        "S0": int(population) - i0 - r0, "E0": 0, "I0": i0, "R0": r0,
        "days": int(days), "dt": 1.0, "latent_infectiousness": 0.0,
    }
