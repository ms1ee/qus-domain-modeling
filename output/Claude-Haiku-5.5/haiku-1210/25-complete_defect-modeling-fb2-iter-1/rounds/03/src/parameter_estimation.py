"""Parameter estimation for the SIR and SEIR models (PRD 2.2).

Fits transmission/recovery (and incubation) rates to the processed Hubei data
(active infectious cases I and cumulative removed R) using bounded
least-squares (trust-region reflective) from several starting points, followed
by a Nelder-Mead refinement. Standard errors come from the finite-difference
Jacobian of the scaled residuals.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares, minimize

from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from reporting import write_lines

logger = logging.getLogger(__name__)

SIR_PARAMETER_NAMES = ("beta", "gamma")
SIR_BOUNDS = ((1e-6, 5.0), (1e-6, 5.0))
SIR_STARTS = ((0.2, 0.1), (0.5, 0.2), (1.0, 0.3))

SEIR_PARAMETER_NAMES = ("beta", "sigma", "gamma")
SEIR_BOUNDS = ((1e-6, 5.0), (1e-6, 5.0), (1e-6, 5.0))
SEIR_STARTS = ((0.3, 0.1, 0.1), (0.6, 0.3, 0.2), (1.0, 0.5, 0.3))


@dataclass
class EstimatedParameter:
    """A fitted parameter with its standard error."""

    name: str
    fitted_value: float
    error: float


@dataclass
class EstimationResult:
    """Outcome of fitting one model to the observed data."""

    model: str
    method: str
    parameters: list = field(default_factory=list)
    rmse: float = float("nan")
    cost: float = float("nan")
    converged: bool = False
    predicted_I: np.ndarray = None
    predicted_R: np.ndarray = None


def simulate_sir(params, population, initial_I, initial_R, days) -> dict:
    """Run the SIR model with parameters (beta, gamma) and the given initial state."""
    beta, gamma = float(params[0]), float(params[1])
    model = SIRModel(
        {
            "N": population,
            "beta": beta,
            "gamma": gamma,
            "S0": population - initial_I - initial_R,
            "I0": initial_I,
            "R0": initial_R,
            "days": days,
            "dt": 1.0,
        }
    )
    return model.run_simulation()


def simulate_seir(params, population, initial_I, initial_R, days) -> dict:
    """Run the SEIR model with parameters (beta, sigma, gamma) and E0 = 0."""
    beta, sigma, gamma = float(params[0]), float(params[1]), float(params[2])
    model = SEIRModel(
        {
            "N": population,
            "beta": beta,
            "sigma": sigma,
            "gamma": gamma,
            "S0": population - initial_I - initial_R,
            "E0": 0.0,
            "I0": initial_I,
            "R0": initial_R,
            "days": days,
            "dt": 1.0,
        }
    )
    return model.run_simulation()


def _standard_errors(residuals, x: np.ndarray) -> np.ndarray:
    """Standard errors from the finite-difference Jacobian of the residuals."""
    base = residuals(x)
    m, n = base.size, x.size
    jacobian = np.zeros((m, n))
    for j in range(n):
        step = 1e-6 * max(abs(x[j]), 1e-3)
        shifted = x.copy()
        shifted[j] += step
        jacobian[:, j] = (residuals(shifted) - base) / step
    dof = m - n
    if dof <= 0:
        return np.full(n, np.nan)
    sigma2 = float(base @ base) / dof
    try:
        covariance = sigma2 * np.linalg.inv(jacobian.T @ jacobian)
    except np.linalg.LinAlgError:
        covariance = sigma2 * np.linalg.pinv(jacobian.T @ jacobian)
    return np.sqrt(np.clip(np.diag(covariance), 0.0, None))


def _fit(model_name, simulate, bounds, starts, parameter_names, observed_I, observed_R):
    """Generic bounded fit shared by the SIR and SEIR estimators."""
    observed_I = np.asarray(observed_I, dtype=float)
    observed_R = np.asarray(observed_R, dtype=float)
    if observed_I.shape != observed_R.shape or observed_I.size < 3:
        raise ValueError("observed I and R must have the same length (at least 3)")
    days = observed_I.size - 1
    scale_I = max(float(np.max(np.abs(observed_I))), 1.0)
    scale_R = max(float(np.max(np.abs(observed_R))), 1.0)
    failure = np.full(2 * observed_I.size, 1e3)

    def residuals(params):
        try:
            prediction = simulate(params, days)
        except (ValueError, FloatingPointError):
            return failure
        return np.concatenate(
            [
                (prediction["I"] - observed_I) / scale_I,
                (prediction["R"] - observed_R) / scale_R,
            ]
        )

    lower = np.array([b[0] for b in bounds], dtype=float)
    upper = np.array([b[1] for b in bounds], dtype=float)

    candidates = []
    for start in starts:
        x0 = np.clip(np.asarray(start, dtype=float), lower, upper)
        try:
            fit = least_squares(
                residuals,
                x0,
                bounds=(lower, upper),
                method="trf",
                x_scale="jac",
                max_nfev=2000,
            )
        except (ValueError, np.linalg.LinAlgError) as exc:
            logger.warning("%s least-squares start %s failed: %s", model_name, start, exc)
            continue
        candidates.append((float(fit.cost), np.asarray(fit.x), bool(fit.success),
                           "least_squares (trf)"))
    if not candidates:
        raise RuntimeError(f"{model_name} fitting failed for every starting point")

    cost, x, converged, method = min(candidates, key=lambda item: item[0])

    # Derivative-free refinement as an independent algorithm cross-check.
    refinement = minimize(
        lambda p: 0.5 * float(np.sum(residuals(p) ** 2)),
        x,
        method="Nelder-Mead",
        bounds=list(bounds),
        options={"xatol": 1e-8, "fatol": 1e-10, "maxiter": 4000},
    )
    if float(refinement.fun) < cost:
        cost = float(refinement.fun)
        x = np.asarray(refinement.x, dtype=float)
        converged = bool(refinement.success)
        method = "Nelder-Mead refinement"

    x = np.clip(x, lower, upper)
    prediction = simulate(x, days)
    errors = _standard_errors(residuals, x)
    squared = np.concatenate(
        [
            (prediction["I"] - observed_I) ** 2,
            (prediction["R"] - observed_R) ** 2,
        ]
    )
    parameters = [
        EstimatedParameter(name, float(value), float(error))
        for name, value, error in zip(parameter_names, x, errors)
    ]
    logger.info("%s fit: %s, cost=%.4g", model_name, method, cost)
    return EstimationResult(
        model=model_name,
        method=method,
        parameters=parameters,
        rmse=float(np.sqrt(np.mean(squared))),
        cost=cost,
        converged=converged,
        predicted_I=np.asarray(prediction["I"], dtype=float),
        predicted_R=np.asarray(prediction["R"], dtype=float),
    )


def fit_sir(population: float, observed_I, observed_R) -> EstimationResult:
    """Estimate beta and gamma of the SIR model from observed I and R series."""
    population = float(population)
    initial_I = max(float(observed_I[0]), 1.0)
    initial_R = float(observed_R[0])

    def simulate(params, days):
        return simulate_sir(params, population, initial_I, initial_R, days)

    return _fit("SIR", simulate, SIR_BOUNDS, SIR_STARTS, SIR_PARAMETER_NAMES,
                observed_I, observed_R)


def fit_seir(population: float, observed_I, observed_R) -> EstimationResult:
    """Estimate beta, sigma and gamma of the SEIR model from observed I and R series."""
    population = float(population)
    initial_I = max(float(observed_I[0]), 1.0)
    initial_R = float(observed_R[0])

    def simulate(params, days):
        return simulate_seir(params, population, initial_I, initial_R, days)

    return _fit("SEIR", simulate, SEIR_BOUNDS, SEIR_STARTS, SEIR_PARAMETER_NAMES,
                observed_I, observed_R)


def write_estimation_report(results, path, population) -> str:
    """Write fitted values, standard errors and fit quality to a text file.

    Args:
        results: iterable of EstimationResult objects.
        path: output path (output/results/parameter_estimation.txt).
        population: population used in the fits.
    """
    lines = [
        "Parameter estimation results",
        f"Population N = {population:.0f}",
        "Data: Hubei Province daily active infectious cases (I) and cumulative removed (R)",
        "Error = standard error from the finite-difference Jacobian of the scaled residuals",
        "",
    ]
    for result in results:
        lines.append(f"Model: {result.model}")
        lines.append(f"Method: {result.method}")
        lines.append(f"Converged: {result.converged}")
        lines.append(f"Cost: {result.cost:.6g}")
        lines.append(f"RMSE (I and R, original units): {result.rmse:.4f}")
        for parameter in result.parameters:
            relative = (
                parameter.error / abs(parameter.fitted_value)
                if parameter.fitted_value != 0.0 else float("nan")
            )
            lines.append(
                f"  {parameter.name}: fitted={parameter.fitted_value:.6f}, "
                f"error={parameter.error:.6f}, relative_error={relative:.4%}"
            )
        values = {p.name: p.fitted_value for p in result.parameters}
        if result.model == "SIR" and values.get("gamma", 0.0) > 0:
            lines.append(f"  Estimated R0 = beta/gamma = {values['beta'] / values['gamma']:.4f}")
        lines.append("")
    return write_lines(Path(path), lines)
