"""Parameter estimation for SI, SIR and SEIR models fitted to observed data."""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Sequence, Tuple, Union

import numpy as np
from scipy.optimize import least_squares, minimize

from config import write_text_file
from models.common import rk4_integrate

logger = logging.getLogger(__name__)

PathLike = Union[str, Path]
FIT_DT = 0.2  # integration step used while fitting (days)
SUPPORTED_METHODS = ("least_squares", "nelder-mead")


@dataclass
class EstimationResult:
    """A fitted parameter with its standard error."""

    model_name: str
    parameter_name: str
    fitted_value: float
    error: float
    relative_error: float


@dataclass
class ModelFit:
    """Result of fitting one model to the observed data."""

    model_name: str
    parameters: Dict[str, float]
    standard_errors: Dict[str, float]
    predicted_cumulative: np.ndarray
    results: List[EstimationResult] = field(default_factory=list)
    rmse_cumulative: float = 0.0


# --------------------------------------------------------------- simulators
def simulate_si(beta_eff: float, population: float, s0: float, i0: float,
                days: int, dt: float = FIT_DT) -> Tuple[np.ndarray, np.ndarray]:
    """Return (S, I) sampled daily for the SI model with rate beta_eff = beta*r."""
    rate = beta_eff / population

    def deriv(y: np.ndarray) -> np.ndarray:
        new = rate * y[0] * y[1]
        return np.array([-new, new])

    history = rk4_integrate(deriv, [s0, i0], days, dt)
    return history[:, 0], history[:, 1]


def simulate_sir(beta: float, gamma: float, population: float, s0: float, i0: float,
                 r0: float, days: int, dt: float = FIT_DT) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (S, I, R) sampled daily for the SIR model."""

    def deriv(y: np.ndarray) -> np.ndarray:
        s, i = y[0], y[1]
        new = beta * s * i / population
        return np.array([-new, new - gamma * i, gamma * i])

    history = rk4_integrate(deriv, [s0, i0, r0], days, dt)
    return history[:, 0], history[:, 1], history[:, 2]


def simulate_seir(beta: float, sigma: float, gamma: float, population: float,
                  s0: float, e0: float, i0: float, r0: float, days: int,
                  dt: float = FIT_DT) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Return (S, E, I, R) sampled daily for the SEIR model."""

    def deriv(y: np.ndarray) -> np.ndarray:
        s, e, i = y[0], y[1], y[2]
        new = beta * s * i / population
        return np.array([-new, new - sigma * e, sigma * e - gamma * i, gamma * i])

    history = rk4_integrate(deriv, [s0, e0, i0, r0], days, dt)
    return history[:, 0], history[:, 1], history[:, 2], history[:, 3]


def _standard_errors(residual: Callable[[np.ndarray], np.ndarray], params: np.ndarray,
                     lower: np.ndarray, upper: np.ndarray) -> np.ndarray:
    """Asymptotic standard errors from a finite-difference Jacobian."""
    r0 = residual(params)
    n_obs, n_par = r0.size, params.size
    jac = np.zeros((n_obs, n_par))
    for j in range(n_par):
        h = 1e-6 * max(abs(params[j]), 1e-3)
        up = params.copy()
        dn = params.copy()
        up[j] = min(params[j] + h, upper[j])
        dn[j] = max(params[j] - h, lower[j])
        span = up[j] - dn[j]
        if span <= 0:
            continue
        jac[:, j] = (residual(up) - residual(dn)) / span
    try:
        cov = np.linalg.pinv(jac.T @ jac)
    except np.linalg.LinAlgError:
        return np.full(n_par, np.nan)
    dof = max(n_obs - n_par, 1)
    sigma2 = float(np.sum(r0 ** 2)) / dof
    return np.sqrt(np.clip(np.diag(cov) * sigma2, 0.0, None))


class ParameterEstimator:
    """Fits epidemic models to observed data.

    method: "least_squares" (trust-region reflective, multi-start) or
            "nelder-mead" (derivative-free simplex, multi-start).
    """

    def __init__(self, method: str = "least_squares", tolerance: float = 1e-8,
                 max_iterations: int = 200) -> None:
        if method not in SUPPORTED_METHODS:
            raise ValueError(f"unsupported method {method!r}; choose from {SUPPORTED_METHODS}")
        if tolerance <= 0:
            raise ValueError("tolerance must be positive")
        if int(max_iterations) < 1:
            raise ValueError("max_iterations must be at least 1")
        self.method = method
        self.tolerance = float(tolerance)
        self.max_iterations = int(max_iterations)

    def _optimise(self, residual: Callable[[np.ndarray], np.ndarray],
                  starts: Sequence[Sequence[float]], lower: np.ndarray,
                  upper: np.ndarray) -> np.ndarray:
        """Run the optimiser from every start and return the best parameters."""
        best_params = None
        best_cost = math.inf
        span = upper - lower
        for start in starts:
            x0 = np.clip(np.asarray(start, dtype=float),
                         lower + 1e-9 * span, upper - 1e-9 * span)
            try:
                if self.method == "least_squares":
                    res = least_squares(residual, x0, bounds=(lower, upper),
                                        xtol=self.tolerance, ftol=self.tolerance,
                                        gtol=self.tolerance, max_nfev=self.max_iterations)
                    params = res.x
                    cost = float(np.sum(res.fun ** 2))
                else:
                    res = minimize(lambda p: float(np.sum(residual(p) ** 2)), x0,
                                   method="Nelder-Mead",
                                   bounds=list(zip(lower, upper)),
                                   options={"xatol": self.tolerance,
                                            "fatol": self.tolerance,
                                            "maxiter": self.max_iterations})
                    params = res.x
                    cost = float(res.fun)
            except (ValueError, FloatingPointError, np.linalg.LinAlgError) as exc:
                logger.warning("Optimisation from start %s failed: %s", list(start), exc)
                continue
            if np.isfinite(cost) and cost < best_cost:
                best_cost = cost
                best_params = np.asarray(params, dtype=float)
        if best_params is None:
            raise RuntimeError("parameter estimation failed for every starting point")
        return best_params

    def fit_si(self, cumulative_obs: Sequence[float], population: float) -> ModelFit:
        """Fit beta_eff = beta * r of the SI model to cumulative confirmed cases."""
        observed = np.asarray(cumulative_obs, dtype=float)
        days = len(observed) - 1
        i0 = max(observed[0], 1.0)
        s0 = population - i0
        scale = max(float(np.max(observed)), 1.0)

        def residual(p: np.ndarray) -> np.ndarray:
            _, i_sim = simulate_si(p[0], population, s0, i0, days)
            return (i_sim - observed) / scale

        lower = np.array([1e-6])
        upper = np.array([10.0])
        starts = [[0.05], [0.2], [0.5]]
        params = self._optimise(residual, starts, lower, upper)
        errors = _standard_errors(residual, params, lower, upper)
        _, i_pred = simulate_si(params[0], population, s0, i0, days)
        return _make_fit("SI", ["beta_eff"], params, errors, i_pred)

    def fit_sir(self, active_obs: Sequence[float], removed_obs: Sequence[float],
                population: float) -> ModelFit:
        """Fit beta and gamma of the SIR model to active cases and removed cases."""
        active = np.asarray(active_obs, dtype=float)
        removed = np.asarray(removed_obs, dtype=float)
        days = len(active) - 1
        i0 = max(active[0], 1.0)
        r0 = max(removed[0], 0.0)
        s0 = population - i0 - r0
        if s0 <= 0:
            raise ValueError("initial population is exhausted by the observed data")
        scale = max(float(np.max(active)), float(np.max(removed)), 1.0)

        def residual(p: np.ndarray) -> np.ndarray:
            _, i_sim, r_sim = simulate_sir(p[0], p[1], population, s0, i0, r0, days)
            return np.concatenate([i_sim - active, r_sim - removed]) / scale

        lower = np.array([1e-6, 1e-6])
        upper = np.array([10.0, 10.0])
        starts = [[0.2, 0.05], [0.3, 0.1], [0.5, 0.1], [1.0, 0.2]]
        params = self._optimise(residual, starts, lower, upper)
        errors = _standard_errors(residual, params, lower, upper)
        _, i_pred, r_pred = simulate_sir(params[0], params[1], population, s0, i0, r0, days)
        return _make_fit("SIR", ["beta", "gamma"], params, errors, i_pred + r_pred)

    def fit_seir(self, exposed_obs: Sequence[float], active_obs: Sequence[float],
                 removed_obs: Sequence[float], population: float) -> ModelFit:
        """Fit beta, sigma and gamma of the SEIR model (exposed series sets E0)."""
        exposed = np.asarray(exposed_obs, dtype=float)
        active = np.asarray(active_obs, dtype=float)
        removed = np.asarray(removed_obs, dtype=float)
        days = len(active) - 1
        e0 = max(exposed[0], 0.0)
        i0 = max(active[0], 1.0)
        r0 = max(removed[0], 0.0)
        s0 = population - e0 - i0 - r0
        if s0 <= 0:
            raise ValueError("initial population is exhausted by the observed data")
        scale = max(float(np.max(active)), float(np.max(removed)), 1.0)

        def residual(p: np.ndarray) -> np.ndarray:
            _, _, i_sim, r_sim = simulate_seir(p[0], p[1], p[2], population,
                                               s0, e0, i0, r0, days)
            return np.concatenate([i_sim - active, r_sim - removed]) / scale

        lower = np.array([1e-6, 1e-3, 1e-6])
        upper = np.array([10.0, 5.0, 10.0])
        starts = [[0.2, 0.2, 0.05], [0.3, 0.1, 0.1], [0.5, 0.3, 0.1], [1.0, 0.5, 0.2]]
        params = self._optimise(residual, starts, lower, upper)
        errors = _standard_errors(residual, params, lower, upper)
        _, _, i_pred, r_pred = simulate_seir(params[0], params[1], params[2], population,
                                             s0, e0, i0, r0, days)
        return _make_fit("SEIR", ["beta", "sigma", "gamma"], params, errors, i_pred + r_pred)

    def estimate_all(self, observed: Dict[str, object], population: float) -> Dict[str, ModelFit]:
        """Fit SI, SIR and SEIR and compute RMSE against cumulative confirmed cases."""
        cumulative = np.asarray(observed["cumulative_confirmed"], dtype=float)
        fits: Dict[str, ModelFit] = {}
        fits["SI"] = self.fit_si(cumulative, population)
        fits["SIR"] = self.fit_sir(observed["I"], observed["R"], population)
        fits["SEIR"] = self.fit_seir(observed["E"], observed["I"], observed["R"], population)
        for fit in fits.values():
            diff = fit.predicted_cumulative - cumulative[:len(fit.predicted_cumulative)]
            fit.rmse_cumulative = float(np.sqrt(np.mean(diff ** 2)))
        return fits


def _make_fit(model_name: str, names: Sequence[str], params: np.ndarray,
              errors: np.ndarray, predicted: np.ndarray) -> ModelFit:
    """Build a ModelFit with per-parameter EstimationResult entries."""
    values = {name: float(value) for name, value in zip(names, params)}
    std = {name: float(err) for name, err in zip(names, errors)}
    results = []
    for name, value, err in zip(names, params, errors):
        relative = 100.0 * err / abs(value) if value != 0 else float("nan")
        results.append(EstimationResult(model_name, name, float(value),
                                        float(err), float(relative)))
    return ModelFit(model_name, values, std, np.asarray(predicted, dtype=float), results)


def write_estimation_report(path: PathLike, fits: Dict[str, ModelFit], population: float,
                            method: str, num_days: int) -> Path:
    """Write output/results/parameter_estimation.txt."""
    lines = [
        "Parameter estimation results (Hubei Province COVID-19 data)",
        "=" * 60,
        f"Population N: {population:,.0f}",
        f"Observation days: {num_days}",
        f"Optimisation method: {method}",
        "Errors are asymptotic standard errors; relative error = SE / |value| * 100%.",
        "",
    ]
    for fit in fits.values():
        lines.append(f"[{fit.model_name} model]")
        for result in fit.results:
            lines.append(
                f"  {result.parameter_name} = {result.fitted_value:.6g} "
                f"(standard error {result.error:.4g}, "
                f"relative error {result.relative_error:.2f}%)")
        if "gamma" in fit.parameters and fit.parameters["gamma"] > 0:
            beta = fit.parameters.get("beta", fit.parameters.get("beta_eff", 0.0))
            lines.append(f"  R0 = beta/gamma = {beta / fit.parameters['gamma']:.4f}")
        lines.append(f"  RMSE against cumulative confirmed cases = {fit.rmse_cumulative:.2f}")
        lines.append("")
    return write_text_file(path, "\n".join(lines) + "\n")
