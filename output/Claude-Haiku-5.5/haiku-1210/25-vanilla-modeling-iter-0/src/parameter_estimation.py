"""Parameter estimation for the SIR and SEIR models fitted to daily data.

Two algorithms are applied to each model: bounded least squares (trust-region
reflective) and unconstrained Nelder-Mead on the squared residuals. The error
reported is the root-mean-square of residuals normalised by the population.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

import numpy as np
from scipy.optimize import least_squares, minimize

from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from reporting import write_lines

logger = logging.getLogger(__name__)

DT = 0.1
MIN_RATE = 1e-6
MAX_RATE = 5.0
ALGORITHMS = ("least_squares", "nelder_mead")


@dataclass
class EstimationResult:
    """Fitted parameters and fitting error for one algorithm."""

    algorithm: str
    model: str
    fitted_beta: float
    fitted_gamma: float
    fitted_sigma: Optional[float]
    fitting_error: float
    success: bool = True


def _bounded(theta: Sequence[float]) -> np.ndarray:
    """Clip parameter vector into the admissible rate range."""
    return np.clip(np.asarray(theta, dtype=float), MIN_RATE, MAX_RATE)


def simulate_sir(beta: float, gamma: float, population: float, states: Dict[str, np.ndarray]) -> dict:
    """Simulate SIR from the initial values of the observed series."""
    days = len(states["I"]) - 1
    cfg = {"N": population, "beta": beta, "gamma": gamma,
           "S0": float(states["S"][0]), "I0": float(states["I"][0]),
           "R0": float(states["R"][0]), "days": days, "dt": DT}
    return SIRModel(cfg).run_simulation()


def simulate_seir(beta: float, sigma: float, gamma: float, population: float,
                  states: Dict[str, np.ndarray]) -> dict:
    """Simulate SEIR from observed initial values; S0 absorbs the remainder (r = 1)."""
    days = len(states["I"]) - 1
    e0, i0, r0 = float(states["E"][0]), float(states["I"][0]), float(states["R"][0])
    cfg = {"N": population, "beta": beta, "sigma": sigma, "gamma": gamma, "r": 1.0,
           "S0": population - e0 - i0 - r0, "E0": e0, "I0": i0, "R0": r0,
           "days": days, "dt": DT}
    return SEIRModel(cfg).run_simulation()


def _rmse(residual: np.ndarray) -> float:
    """Root-mean-square of a residual vector."""
    return float(np.sqrt(np.mean(np.square(residual))))


def _sir_residual(theta, states, population) -> np.ndarray:
    """Normalised residuals of infectious and recovered series for SIR."""
    beta, gamma = _bounded(theta)
    sim = simulate_sir(beta, gamma, population, states)
    return np.concatenate([(sim["I"] - states["I"]) / population,
                           (sim["R"] - states["R"]) / population])


def _seir_residual(theta, states, population) -> np.ndarray:
    """Normalised residuals of exposed, infectious and recovered series for SEIR."""
    beta, sigma, gamma = _bounded(theta)
    sim = simulate_seir(beta, sigma, gamma, population, states)
    return np.concatenate([(sim["E"] - states["E"]) / population,
                           (sim["I"] - states["I"]) / population,
                           (sim["R"] - states["R"]) / population])


def fit_sir(states: Dict[str, np.ndarray], population: float,
            algorithms: Sequence[str] = ALGORITHMS) -> List[EstimationResult]:
    """Fit beta and gamma of the SIR model to daily S, I, R data.

    Args:
        states: Dictionary of equal-length arrays with keys S, I, R (and optionally E).
        population: Total population N.
        algorithms: Subset of ``ALGORITHMS``.

    Returns:
        One ``EstimationResult`` per algorithm that completed.
    """
    results = []
    x0 = np.array([0.3, 0.1])
    for algo in algorithms:
        try:
            if algo == "least_squares":
                sol = least_squares(_sir_residual, x0, bounds=([MIN_RATE] * 2, [MAX_RATE] * 2),
                                    args=(states, population))
                theta = sol.x
                success = bool(sol.success)
            elif algo == "nelder_mead":
                sol = minimize(lambda th: float(np.sum(_sir_residual(th, states, population) ** 2)),
                               x0, method="Nelder-Mead",
                               options={"maxiter": 2000, "xatol": 1e-8, "fatol": 1e-14})
                theta = sol.x
                success = bool(sol.success)
            else:
                raise ValueError(f"unknown algorithm {algo!r}")
            beta, gamma = _bounded(theta)
            error = _rmse(_sir_residual(theta, states, population))
            results.append(EstimationResult(algo, "SIR", float(beta), float(gamma),
                                            None, error, success))
        except Exception as exc:  # numerical failures are logged, not fatal
            logger.warning("SIR fit with %s failed: %s", algo, exc)
    return results


def fit_seir(states: Dict[str, np.ndarray], population: float,
             algorithms: Sequence[str] = ALGORITHMS) -> List[EstimationResult]:
    """Fit beta, sigma and gamma of the SEIR model to daily S, E, I, R data.

    Args:
        states: Dictionary of equal-length arrays with keys E, I, R.
        population: Total population N.
        algorithms: Subset of ``ALGORITHMS``.

    Returns:
        One ``EstimationResult`` per algorithm that completed.
    """
    results = []
    x0 = np.array([0.3, 0.2, 0.1])
    for algo in algorithms:
        try:
            if algo == "least_squares":
                sol = least_squares(_seir_residual, x0, bounds=([MIN_RATE] * 3, [MAX_RATE] * 3),
                                    args=(states, population))
                theta = sol.x
                success = bool(sol.success)
            elif algo == "nelder_mead":
                sol = minimize(lambda th: float(np.sum(_seir_residual(th, states, population) ** 2)),
                               x0, method="Nelder-Mead",
                               options={"maxiter": 3000, "xatol": 1e-8, "fatol": 1e-14})
                theta = sol.x
                success = bool(sol.success)
            else:
                raise ValueError(f"unknown algorithm {algo!r}")
            beta, sigma, gamma = _bounded(theta)
            error = _rmse(_seir_residual(theta, states, population))
            results.append(EstimationResult(algo, "SEIR", float(beta), float(gamma),
                                            float(sigma), error, success))
        except Exception as exc:
            logger.warning("SEIR fit with %s failed: %s", algo, exc)
    return results


def best_result(results: Sequence[EstimationResult]) -> Optional[EstimationResult]:
    """Return the result with the smallest fitting error, or None."""
    return min(results, key=lambda r: r.fitting_error) if results else None


def write_estimation_report(path: str, sir_results: Sequence[EstimationResult],
                            seir_results: Sequence[EstimationResult],
                            population: float, n_days: int) -> str:
    """Write the parameter estimation result file.

    Args:
        path: Output path (e.g. output/results/parameter_estimation.txt).
        sir_results: SIR fits.
        seir_results: SEIR fits.
        population: Total population used.
        n_days: Number of observation days.

    Returns:
        The output path.
    """
    lines = ["Parameter estimation results",
             f"Observation days: {n_days}",
             f"Population N: {population}",
             "Error metric: RMSE of population-normalised residuals",
             "SIR residuals: infectious and recovered; SEIR residuals: exposed, infectious, recovered",
             ""]
    for label, results in (("SIR", sir_results), ("SEIR", seir_results)):
        lines.append(f"{label} model")
        if not results:
            lines.append("  no successful fit")
        for res in results:
            r0 = res.fitted_beta / res.fitted_gamma
            sigma_text = "" if res.fitted_sigma is None else f" sigma={res.fitted_sigma:.6f};"
            lines.append(f"  algorithm={res.algorithm}; beta={res.fitted_beta:.6f};{sigma_text} "
                         f"gamma={res.fitted_gamma:.6f}; R0={r0:.4f}; "
                         f"fitting_error={res.fitting_error:.6e}; converged={res.success}")
        best = best_result(results)
        if best is not None:
            lines.append(f"  best: {best.algorithm} (error {best.fitting_error:.6e})")
        lines.append("")
    return write_lines(path, lines)
