"""Parameter estimation for SI, SIR and SEIR models fitted to observed data."""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Sequence, Union

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares

from file_utils import write_text

logger = logging.getLogger(__name__)

SUPPORTED_ALGORITHMS = ("least_squares",)


@dataclass
class ParameterEstimate:
    """A fitted parameter with its standard error."""

    parameter_name: str
    fitted_value: float
    estimation_error: float


@dataclass
class FitResult:
    """Outcome of a model fit, including predictions for each fitted series."""

    model_name: str
    estimates: List[ParameterEstimate]
    predictions: Dict[str, np.ndarray]
    rmse: float
    converged: bool
    cost: float
    observations: int

    def value(self, name: str) -> float:
        """Fitted value of a named parameter."""
        for estimate in self.estimates:
            if estimate.parameter_name == name:
                return estimate.fitted_value
        raise KeyError(name)


def _si_rhs(y, t, k, n):
    s, i = y
    new = k * s * i / n
    return [-new, new]


def _sir_rhs(y, t, beta, gamma, n):
    s, i, _ = y
    new = beta * s * i / n
    return [-new, new - gamma * i, gamma * i]


def _seir_rhs(y, t, beta, sigma, gamma, n):
    s, e, i, _ = y
    new = beta * s * i / n
    return [-new, new - sigma * e, sigma * e - gamma * i, gamma * i]


def _as_series(values, name: str) -> np.ndarray:
    arr = np.asarray(values, dtype=float).ravel()
    if arr.size < 3:
        raise ValueError(f"{name}: at least 3 observations are required")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name}: contains non-finite values")
    if np.any(arr < 0):
        raise ValueError(f"{name}: contains negative values")
    return arr


def _check_population(population: float) -> float:
    n = float(population)
    if not math.isfinite(n) or n <= 0:
        raise ValueError("population must be a positive finite number")
    return n


class ParameterEstimator:
    """Fits epidemic model parameters to observed daily series by least squares."""

    def __init__(self, algorithm: str = "least_squares", convergence_tolerance: float = 1e-10) -> None:
        if algorithm not in SUPPORTED_ALGORITHMS:
            raise ValueError(f"unsupported algorithm {algorithm!r}; choose from {SUPPORTED_ALGORITHMS}")
        tol = float(convergence_tolerance)
        if not (math.isfinite(tol) and tol > 0):
            raise ValueError("convergence_tolerance must be a positive number")
        self.algorithm = algorithm
        self.convergence_tolerance = tol

    def fit_si(self, observed_i: Sequence[float], population: float) -> FitResult:
        """Fit the SI transmission coefficient k = beta * r to observed infectious counts."""
        obs_i = _as_series(observed_i, "observed I")
        n = _check_population(population)
        t = np.arange(obs_i.size, dtype=float)
        i0 = max(float(obs_i[0]), 1.0)
        s0 = n - i0

        def simulate(p: np.ndarray) -> Dict[str, np.ndarray]:
            sol = odeint(_si_rhs, [s0, i0], t, args=(float(p[0]), n))
            return {"I": sol[:, 1]}

        return self._fit("SI", ["k"], [0.1], [1e-8], [100.0], simulate, {"I": obs_i})

    def fit_sir(self, observed_i: Sequence[float], observed_r: Sequence[float], population: float) -> FitResult:
        """Fit beta and gamma of the SIR model to observed I and R."""
        obs_i = _as_series(observed_i, "observed I")
        obs_r = _as_series(observed_r, "observed R")
        if obs_i.size != obs_r.size:
            raise ValueError("observed I and R must have the same length")
        n = _check_population(population)
        t = np.arange(obs_i.size, dtype=float)
        i0 = max(float(obs_i[0]), 1.0)
        r0 = float(obs_r[0])
        s0 = n - i0 - r0
        if s0 <= 0:
            raise ValueError("initial susceptible population must be positive")

        def simulate(p: np.ndarray) -> Dict[str, np.ndarray]:
            sol = odeint(_sir_rhs, [s0, i0, r0], t, args=(float(p[0]), float(p[1]), n))
            return {"I": sol[:, 1], "R": sol[:, 2]}

        return self._fit(
            "SIR",
            ["beta", "gamma"],
            [0.3, 0.1],
            [1e-8, 1e-8],
            [10.0, 10.0],
            simulate,
            {"I": obs_i, "R": obs_r},
        )

    def fit_seir(
        self,
        observed_e: Sequence[float],
        observed_i: Sequence[float],
        observed_r: Sequence[float],
        population: float,
    ) -> FitResult:
        """Fit beta, sigma and gamma of the SEIR model to observed E, I and R."""
        obs_e = _as_series(observed_e, "observed E")
        obs_i = _as_series(observed_i, "observed I")
        obs_r = _as_series(observed_r, "observed R")
        if not (obs_e.size == obs_i.size == obs_r.size):
            raise ValueError("observed E, I and R must have the same length")
        n = _check_population(population)
        t = np.arange(obs_i.size, dtype=float)
        e0 = float(obs_e[0])
        i0 = max(float(obs_i[0]), 1.0)
        r0 = float(obs_r[0])
        s0 = n - e0 - i0 - r0
        if s0 <= 0:
            raise ValueError("initial susceptible population must be positive")

        def simulate(p: np.ndarray) -> Dict[str, np.ndarray]:
            sol = odeint(_seir_rhs, [s0, e0, i0, r0], t, args=(float(p[0]), float(p[1]), float(p[2]), n))
            return {"E": sol[:, 1], "I": sol[:, 2], "R": sol[:, 3]}

        return self._fit(
            "SEIR",
            ["beta", "sigma", "gamma"],
            [0.3, 0.2, 0.1],
            [1e-8, 1e-8, 1e-8],
            [10.0, 10.0, 10.0],
            simulate,
            {"E": obs_e, "I": obs_i, "R": obs_r},
        )

    def _fit(
        self,
        model_name: str,
        names: Sequence[str],
        x0: Sequence[float],
        lower: Sequence[float],
        upper: Sequence[float],
        simulate: Callable[[np.ndarray], Dict[str, np.ndarray]],
        observed: Dict[str, np.ndarray],
    ) -> FitResult:
        """Generic bounded least-squares fit with standard errors from the Jacobian."""
        keys = list(observed.keys())
        scales = {k: max(float(np.max(np.abs(observed[k]))), 1.0) for k in keys}
        n_obs = int(sum(observed[k].size for k in keys))
        penalty = np.full(n_obs, 1e3)

        def residuals(p: np.ndarray) -> np.ndarray:
            try:
                pred = simulate(p)
                res = np.concatenate(
                    [(np.asarray(pred[k], dtype=float) - observed[k]) / scales[k] for k in keys]
                )
            except (ArithmeticError, ValueError, FloatingPointError) as exc:
                logger.debug("%s simulation failed for %s: %s", model_name, p, exc)
                return penalty
            if not np.all(np.isfinite(res)):
                return penalty
            return res

        tol = self.convergence_tolerance
        result = least_squares(
            residuals,
            np.asarray(x0, dtype=float),
            bounds=(np.asarray(lower, dtype=float), np.asarray(upper, dtype=float)),
            method="trf",
            xtol=tol,
            ftol=tol,
            gtol=tol,
            max_nfev=5000,
        )
        dof = max(n_obs - len(names), 1)
        sigma2 = float(np.sum(result.fun ** 2)) / dof
        try:
            cov = np.linalg.pinv(result.jac.T @ result.jac) * sigma2
            errors = np.sqrt(np.clip(np.diag(cov), 0.0, None))
        except np.linalg.LinAlgError:
            logger.warning("Covariance estimation failed for %s", model_name)
            errors = np.full(len(names), np.nan)

        predictions = {k: np.asarray(v, dtype=float) for k, v in simulate(result.x).items()}
        rmse = float(np.sqrt(np.mean(np.concatenate([(predictions[k] - observed[k]) ** 2 for k in keys]))))
        if not result.success:
            logger.warning("%s fit did not report success: %s", model_name, result.message)
        estimates = [
            ParameterEstimate(str(name), float(value), float(error))
            for name, value, error in zip(names, result.x, errors)
        ]
        return FitResult(
            model_name=model_name,
            estimates=estimates,
            predictions=predictions,
            rmse=rmse,
            converged=bool(result.success),
            cost=float(result.cost),
            observations=n_obs,
        )


def write_estimation_report(
    results: Sequence[FitResult],
    path: Union[str, Path],
    algorithm: str,
    tolerance: float,
) -> Path:
    """Write fitted parameter values, standard errors and fit statistics to a text file."""
    lines = [
        "Parameter estimation results",
        f"Algorithm: {algorithm}",
        f"Convergence tolerance: {tolerance:g}",
        f"Generated: {datetime.now().isoformat(timespec='seconds')}",
        "",
    ]
    for res in results:
        lines.append(f"Model: {res.model_name}")
        lines.append(f"{'parameter':<12}{'fitted_value':>18}{'estimation_error':>20}")
        for est in res.estimates:
            lines.append(f"{est.parameter_name:<12}{est.fitted_value:>18.8g}{est.estimation_error:>20.8g}")
        if res.model_name == "SIR":
            beta = res.value("beta")
            gamma = res.value("gamma")
            r0 = beta / gamma if gamma > 0 else float("nan")
            lines.append(f"derived R0 (beta/gamma) = {r0:.6f}")
        lines.append(
            f"RMSE = {res.rmse:.6g}; observations = {res.observations}; "
            f"converged = {res.converged}; cost = {res.cost:.6g}"
        )
        lines.append("")
    return write_text(path, lines)
