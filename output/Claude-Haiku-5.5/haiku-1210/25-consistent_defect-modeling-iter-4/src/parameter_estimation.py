"""Parameter estimation for the SI, SIR and SEIR models fitted to real data.

Optimisation runs on log-transformed rates (guaranteeing positivity) using
scipy.optimize.minimize with multi-start initial guesses.
"""

from __future__ import annotations

import logging
import math
import os
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.integrate import odeint
from scipy.optimize import minimize

logger = logging.getLogger(__name__)

LOG_MIN = math.log(1e-8)
LOG_MAX = math.log(50.0)
PENALTY = 1e12


@dataclass
class EstimationResult:
    """Fitted parameters and fit error for one model."""

    model: str
    fitted_beta: float
    fitted_gamma: float | None
    fitted_sigma: float | None
    error: float
    success: bool
    message: str = ""


def _rate(log_value: float) -> float:
    """Map an optimiser variable to a positive rate, clipped to a safe range."""
    return math.exp(min(max(float(log_value), LOG_MIN), LOG_MAX))


class ParameterEstimator:
    """Least-squares calibration of compartmental models to observed data."""

    def __init__(self, algorithm: str = "Nelder-Mead", max_iterations: int = 2000,
                 tolerance: float = 1e-8):
        if algorithm not in ("Nelder-Mead", "Powell"):
            raise ValueError(f"Unsupported algorithm '{algorithm}'")
        if max_iterations <= 0:
            raise ValueError("max_iterations must be positive")
        if tolerance <= 0:
            raise ValueError("tolerance must be positive")
        self.algorithm = algorithm
        self.max_iterations = int(max_iterations)
        self.tolerance = float(tolerance)

    def _minimize(self, objective, starts):
        if self.algorithm == "Nelder-Mead":
            options = {"maxiter": self.max_iterations, "xatol": self.tolerance,
                       "fatol": self.tolerance}
        else:
            options = {"maxiter": self.max_iterations, "xtol": self.tolerance,
                       "ftol": self.tolerance}
        best = None
        for start in starts:
            result = minimize(objective, np.asarray(start, dtype=float),
                              method=self.algorithm, options=options)
            if best is None or result.fun < best.fun:
                best = result
        return best

    @staticmethod
    def _rmse(predicted, observed) -> float:
        return float(np.sqrt(np.mean((np.asarray(predicted) - np.asarray(observed)) ** 2)))

    def fit_si(self, cumulative, population: float) -> EstimationResult:
        """Fit the effective contact rate beta*r of the SI model to cumulative cases."""
        observed = np.asarray(cumulative, dtype=float)
        time = np.arange(len(observed), dtype=float)
        i0 = max(observed[0], 1.0)
        scale = max(observed.max(), 1.0)

        def simulate(k):
            sol = odeint(lambda infected, _t: k * infected * (1.0 - infected / population),
                         i0, time)
            return sol[:, 0]

        def objective(x):
            pred = simulate(_rate(x[0]))
            if not np.all(np.isfinite(pred)):
                return PENALTY
            return float(np.sum(((pred - observed) / scale) ** 2))

        best = self._minimize(objective, [[math.log(v)] for v in (0.05, 0.3, 1.0)])
        k = _rate(best.x[0])
        return EstimationResult("SI", k, None, None, self._rmse(simulate(k), observed),
                                bool(best.success), "fitted_beta is the effective rate beta*r")

    def fit_sir(self, infectious, removed, population: float) -> EstimationResult:
        """Fit beta and gamma of the SIR model to active infectious and removed counts."""
        i_obs = np.asarray(infectious, dtype=float)
        r_obs = np.asarray(removed, dtype=float)
        time = np.arange(len(i_obs), dtype=float)
        i0 = max(i_obs[0], 1.0)
        r0 = max(r_obs[0], 0.0)
        y0 = [population - i0 - r0, i0, r0]
        scale_i = max(i_obs.max(), 1.0)
        scale_r = max(r_obs.max(), 1.0)

        def simulate(beta, gamma):
            def rhs(y, _t):
                s, i, _r = y
                inf = beta * s * i / population
                return np.array([-inf, inf - gamma * i, gamma * i])
            return odeint(rhs, y0, time)

        def objective(x):
            sol = simulate(_rate(x[0]), _rate(x[1]))
            if not np.all(np.isfinite(sol)):
                return PENALTY
            return float(np.sum(((sol[:, 1] - i_obs) / scale_i) ** 2)
                         + np.sum(((sol[:, 2] - r_obs) / scale_r) ** 2))

        starts = [[math.log(b), math.log(g)] for b in (0.1, 0.5, 1.0) for g in (0.05, 0.2)]
        best = self._minimize(objective, starts)
        beta, gamma = _rate(best.x[0]), _rate(best.x[1])
        sol = simulate(beta, gamma)
        return EstimationResult("SIR", beta, gamma, None, self._rmse(sol[:, 1], i_obs),
                                bool(best.success))

    def fit_seir(self, infectious, removed, exposed, population: float) -> EstimationResult:
        """Fit beta, sigma and gamma of the SEIR model (E is unobserved, used for initialisation)."""
        i_obs = np.asarray(infectious, dtype=float)
        r_obs = np.asarray(removed, dtype=float)
        time = np.arange(len(i_obs), dtype=float)
        e0 = max(float(exposed[0]), 0.0)
        i0 = max(i_obs[0], 1.0)
        r0 = max(r_obs[0], 0.0)
        y0 = [population - e0 - i0 - r0, e0, i0, r0]
        scale_i = max(i_obs.max(), 1.0)
        scale_r = max(r_obs.max(), 1.0)

        def simulate(beta, sigma, gamma):
            def rhs(y, _t):
                s, e, i, _r = y
                force = beta * s * i / population
                return np.array([-force, force - sigma * e, sigma * e - gamma * i, gamma * i])
            return odeint(rhs, y0, time)

        def objective(x):
            sol = simulate(_rate(x[0]), _rate(x[1]), _rate(x[2]))
            if not np.all(np.isfinite(sol)):
                return PENALTY
            return float(np.sum(((sol[:, 2] - i_obs) / scale_i) ** 2)
                         + np.sum(((sol[:, 3] - r_obs) / scale_r) ** 2))

        starts = [[math.log(b), math.log(s), math.log(g)]
                  for b, s, g in ((0.3, 0.2, 0.1), (1.0, 0.5, 0.1),
                                  (0.5, 0.2, 0.05), (1.0, 0.2, 0.2))]
        best = self._minimize(objective, starts)
        beta, sigma, gamma = _rate(best.x[0]), _rate(best.x[1]), _rate(best.x[2])
        sol = simulate(beta, sigma, gamma)
        return EstimationResult("SEIR", beta, gamma, sigma, self._rmse(sol[:, 2], i_obs),
                                bool(best.success))

    def estimate_all(self, processed: pd.DataFrame, population: float) -> dict:
        """Fit SI, SIR and SEIR models to the processed data frame."""
        infectious = processed["dailyI"].to_numpy(float)
        removed = processed["dailyR"].to_numpy(float)
        exposed = processed["dailyE"].to_numpy(float)
        cumulative = processed["cumulative_confirmed"].to_numpy(float)
        results = {
            "SI": self.fit_si(cumulative, population),
            "SIR": self.fit_sir(infectious, removed, population),
            "SEIR": self.fit_seir(infectious, removed, exposed, population),
        }
        for name, result in results.items():
            logger.info("%s fit: beta=%.6g gamma=%s sigma=%s RMSE=%.4f",
                        name, result.fitted_beta, result.fitted_gamma,
                        result.fitted_sigma, result.error)
        return results


def write_estimation_results(results: dict, path: str) -> str:
    """Write fitted parameters and errors to a text file."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    lines = ["Parameter estimation results", "=" * 40]
    for name, result in results.items():
        lines.append(f"Model: {name}")
        lines.append(f"  fitted_beta  : {result.fitted_beta:.6g}"
                     + ("  (beta*r, effective contact rate)" if name == "SI" else ""))
        if result.fitted_gamma is not None:
            lines.append(f"  fitted_gamma : {result.fitted_gamma:.6g}")
        if result.fitted_sigma is not None:
            lines.append(f"  fitted_sigma : {result.fitted_sigma:.6g}")
        lines.append(f"  error (RMSE) : {result.error:.4f}")
        lines.append(f"  converged    : {result.success}")
        if result.message:
            lines.append(f"  note         : {result.message}")
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return path
