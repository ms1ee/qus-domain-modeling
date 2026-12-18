"""Parameter estimation for the SIR and SEIR models fitted to the COVID-19 data."""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Sequence

import numpy as np
from scipy.optimize import least_squares, minimize

from file_utils import write_lines
from models.seir_model import SEIRModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)


@dataclass
class ParameterEstimate:
    """One fitted parameter with its standard error."""

    parameter_name: str
    fitted_value: float
    error: float


@dataclass
class EstimationResult:
    """Outcome of fitting one model to observed data."""

    model_name: str
    method: str
    estimates: List[ParameterEstimate]
    mse: float
    observed_days: int
    predicted: Dict[str, np.ndarray] = field(default_factory=dict)

    @property
    def rmse(self) -> float:
        return math.sqrt(self.mse) if self.mse >= 0 else float("nan")

    def value(self, name: str) -> float:
        for estimate in self.estimates:
            if estimate.parameter_name == name:
                return estimate.fitted_value
        raise KeyError(name)


def _prepare_series(name: str, values) -> np.ndarray:
    """Validate an observed series (1-D, finite, non-negative, at least 3 points)."""
    array = np.asarray(values, dtype=float)
    if array.ndim != 1 or array.size < 3:
        raise ValueError(f"{name} must be a 1-D series with at least 3 points")
    if not np.all(np.isfinite(array)):
        raise ValueError(f"{name} contains non-finite values")
    if np.any(array < 0):
        raise ValueError(f"{name} contains negative values")
    return array


def _forward_jacobian(
    residual: Callable[[np.ndarray], np.ndarray], params: np.ndarray, upper: np.ndarray
) -> np.ndarray:
    """Finite-difference Jacobian of the residual vector at ``params``."""
    base = residual(params)
    jacobian = np.zeros((base.size, params.size))
    for index in range(params.size):
        step = 1e-6 * max(abs(params[index]), 1e-3)
        if params[index] + step > upper[index]:
            step = -step
        shifted = params.copy()
        shifted[index] = params[index] + step
        jacobian[:, index] = (residual(shifted) - base) / step
    return jacobian


def _standard_errors(jacobian: np.ndarray, residuals: np.ndarray, n_params: int) -> np.ndarray:
    """Asymptotic standard errors from the Gauss-Newton covariance estimate."""
    dof = residuals.size - n_params
    if dof <= 0:
        return np.full(n_params, np.nan)
    s_squared = float(residuals @ residuals) / dof
    try:
        covariance = np.linalg.pinv(jacobian.T @ jacobian) * s_squared
    except np.linalg.LinAlgError:
        return np.full(n_params, np.nan)
    return np.sqrt(np.clip(np.diag(covariance), 0.0, None))


def _fit_model(
    model_name: str,
    names: Sequence[str],
    x0: Sequence[float],
    lower: Sequence[float],
    upper: Sequence[float],
    simulate: Callable[[np.ndarray], Dict[str, np.ndarray]],
    observed_i: np.ndarray,
    observed_r: np.ndarray,
) -> EstimationResult:
    """Fit parameters by least squares (TRF) and bounded L-BFGS-B; keep the better one."""
    lower_arr = np.asarray(lower, dtype=float)
    upper_arr = np.asarray(upper, dtype=float)
    scale = max(1.0, float(np.max(np.abs(np.concatenate([observed_i, observed_r])))))

    def residual(params: np.ndarray) -> np.ndarray:
        clipped = np.clip(params, lower_arr, upper_arr)
        simulated = simulate(clipped)
        return np.concatenate(
            [(simulated["I"] - observed_i) / scale, (simulated["R"] - observed_r) / scale]
        )

    def sse(params: np.ndarray) -> float:
        return float(np.sum(residual(params) ** 2))

    start = np.asarray(x0, dtype=float)
    candidates = []
    try:
        trf = least_squares(residual, start, bounds=(lower_arr, upper_arr))
        candidates.append(("least_squares (trust-region reflective)", trf.x))
    except (ValueError, FloatingPointError) as exc:
        logger.warning("%s: least_squares failed: %s", model_name, exc)
    bounded = minimize(
        sse, start, method="L-BFGS-B", bounds=list(zip(lower_arr, upper_arr))
    )
    candidates.append(("L-BFGS-B (bounded minimisation)", bounded.x))

    method, best = min(candidates, key=lambda item: sse(np.clip(item[1], lower_arr, upper_arr)))
    best = np.clip(best, lower_arr, upper_arr)
    residuals = residual(best)
    jacobian = _forward_jacobian(residual, best, upper_arr)
    errors = _standard_errors(jacobian, residuals, best.size)
    simulated = simulate(best)
    mse = float(
        np.mean(
            np.concatenate(
                [(simulated["I"] - observed_i) ** 2, (simulated["R"] - observed_r) ** 2]
            )
        )
    )
    estimates = [
        ParameterEstimate(name, float(value), float(error))
        for name, value, error in zip(names, best, errors)
    ]
    predicted = {key: np.asarray(value) for key, value in simulated.items() if key != "time"}
    logger.info("%s fit finished with %s; SSE=%.6g", model_name, method, sse(best))
    return EstimationResult(
        model_name=model_name,
        method=method,
        estimates=estimates,
        mse=mse,
        observed_days=observed_i.size - 1,
        predicted=predicted,
    )


def fit_sir(observed_i, observed_r, population: float, dt: float = 0.1) -> EstimationResult:
    """Estimate beta and gamma of the SIR model from active infections and removed counts."""
    series_i = _prepare_series("observed_I", observed_i)
    series_r = _prepare_series("observed_R", observed_r)
    if series_i.size != series_r.size:
        raise ValueError("observed_I and observed_R must have the same length")
    if population <= 0:
        raise ValueError("population must be positive")
    i0, r0 = float(series_i[0]), float(series_r[0])
    s0 = float(population) - i0 - r0
    if s0 < 0:
        raise ValueError("observed initial infections and removals exceed the population")
    days = series_i.size - 1

    def simulate(params: np.ndarray) -> Dict[str, np.ndarray]:
        model = SIRModel(
            {
                "N": population,
                "beta": float(params[0]),
                "gamma": float(params[1]),
                "S0": s0,
                "I0": i0,
                "R0": r0,
                "days": days,
                "dt": dt,
            }
        )
        return model.run_simulation()

    return _fit_model(
        "SIR",
        ["beta", "gamma"],
        [0.3, 0.1],
        [1e-6, 1e-6],
        [5.0, 5.0],
        simulate,
        series_i,
        series_r,
    )


def fit_seir(
    observed_e, observed_i, observed_r, population: float, dt: float = 0.1
) -> EstimationResult:
    """Estimate beta_eff (= beta*r with r fixed to 1), sigma and gamma of the SEIR model."""
    series_e = _prepare_series("observed_E", observed_e)
    series_i = _prepare_series("observed_I", observed_i)
    series_r = _prepare_series("observed_R", observed_r)
    if not (series_e.size == series_i.size == series_r.size):
        raise ValueError("observed series must have the same length")
    if population <= 0:
        raise ValueError("population must be positive")
    e0, i0, r0 = float(series_e[0]), float(series_i[0]), float(series_r[0])
    s0 = float(population) - e0 - i0 - r0
    if s0 < 0:
        raise ValueError("observed initial states exceed the population")
    days = series_i.size - 1

    def simulate(params: np.ndarray) -> Dict[str, np.ndarray]:
        model = SEIRModel(
            {
                "N": population,
                "beta": float(params[0]),
                "sigma": float(params[1]),
                "gamma": float(params[2]),
                "r": 1.0,
                "S0": s0,
                "E0": e0,
                "I0": i0,
                "R0": r0,
                "days": days,
                "dt": dt,
            }
        )
        return model.run_simulation()

    return _fit_model(
        "SEIR",
        ["beta_effective", "sigma", "gamma"],
        [0.3, 0.2, 0.1],
        [1e-6, 0.01, 0.01],
        [5.0, 2.0, 2.0],
        simulate,
        series_i,
        series_r,
    )


def write_estimation_report(results: Sequence[EstimationResult], path) -> Path:
    """Write fitted parameters, standard errors and fit quality to a text file."""
    lines = ["Parameter estimation results", "=" * 40]
    for result in results:
        lines.append(f"Model: {result.model_name}")
        lines.append(f"Method: {result.method}")
        lines.append(f"Observed days: {result.observed_days}")
        lines.append(f"{'Parameter':<18}{'Fitted_value':>16}{'Standard_error':>18}")
        for estimate in result.estimates:
            lines.append(
                f"{estimate.parameter_name:<18}{estimate.fitted_value:>16.6g}{estimate.error:>18.6g}"
            )
        if result.model_name == "SIR":
            beta = result.value("beta")
            gamma = result.value("gamma")
            r0 = beta / gamma if gamma > 0 else float("inf")
            lines.append(f"Derived R0 = beta/gamma = {r0:.4f}")
        lines.append(f"MSE (I and R series): {result.mse:.6g}")
        lines.append(f"RMSE (I and R series): {result.rmse:.6g}")
        lines.append("-" * 40)
    return write_lines(path, lines)
