"""Parameter estimation for the SIR and SEIR models.

Fits the transmission/recovery (and progression) rates to observed infectious
and removed counts by minimising residuals of ODE solutions with scipy.
"""

import logging
import math
import os
from dataclasses import dataclass

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares, minimize

logger = logging.getLogger(__name__)

PARAMETER_UPPER_BOUND = 5.0


@dataclass
class EstimationResult:
    """Fitted parameters and the fit error (RMSE of the infectious counts)."""

    fitted_beta: float
    fitted_gamma: float
    fitted_sigma: float
    error: float
    model_name: str = "SIR"
    method: str = "least_squares"


class ParameterEstimator:
    """Least-squares (or Nelder-Mead) fitting of SIR and SEIR parameters."""

    METHODS = ("least_squares", "nelder-mead")

    def __init__(self, method="least_squares", tolerance=1e-8, max_nfev=2000):
        if method not in self.METHODS:
            raise ValueError(f"method must be one of {self.METHODS}, got {method!r}")
        if tolerance <= 0:
            raise ValueError("tolerance must be positive")
        self.method = method
        self.tolerance = float(tolerance)
        self.max_nfev = int(max_nfev)

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _validate_series(observed_I, observed_R, population):
        infected = np.asarray(observed_I, dtype=float)
        removed = np.asarray(observed_R, dtype=float)
        if infected.ndim != 1 or infected.size < 3:
            raise ValueError("observed infectious series must be 1-D with >= 3 points")
        if infected.shape != removed.shape:
            raise ValueError("observed I and R series must have the same length")
        if not (np.all(np.isfinite(infected)) and np.all(np.isfinite(removed))):
            raise ValueError("observed series contain non-finite values")
        if population <= 0:
            raise ValueError("population must be positive")
        return infected, removed

    @staticmethod
    def _rmse(predicted, observed):
        return float(np.sqrt(np.mean((np.asarray(predicted) - np.asarray(observed)) ** 2)))

    def _optimize(self, residual_fn, starts, upper):
        """Minimise sum of squared residuals from several starting points."""
        lower = np.zeros(len(upper))
        upper = np.asarray(upper, dtype=float)

        def clipped(params):
            return residual_fn(np.clip(params, lower, upper))

        best_x, best_cost = None, np.inf
        for start in starts:
            x0 = np.clip(np.asarray(start, dtype=float), 1e-6, upper - 1e-6)
            try:
                if self.method == "least_squares":
                    sol = least_squares(clipped, x0, bounds=(lower, upper),
                                        xtol=self.tolerance, ftol=self.tolerance,
                                        gtol=self.tolerance, max_nfev=self.max_nfev)
                    x, cost = sol.x, float(sol.cost)
                else:
                    sol = minimize(lambda p: float(np.sum(clipped(p) ** 2)), x0,
                                   method="Nelder-Mead",
                                   options={"xatol": self.tolerance,
                                            "fatol": self.tolerance,
                                            "maxfev": self.max_nfev})
                    x, cost = sol.x, float(sol.fun)
            except Exception as exc:  # noqa: BLE001 - try the next start point
                logger.warning("optimisation from %s failed: %s", start, exc)
                continue
            x = np.clip(x, lower, upper)
            if np.isfinite(cost) and cost < best_cost:
                best_x, best_cost = x, cost
        if best_x is None:
            raise RuntimeError("parameter optimisation did not converge from any start")
        return best_x, best_cost

    # ------------------------------------------------------------------- SIR
    @staticmethod
    def _sir_trajectory(beta, gamma, population, i0, r0, t):
        s0 = max(population - i0 - r0, 0.0)

        def rhs(y, _t):
            s, i, _r = y
            new = beta * s * i / population
            return [-new, new - gamma * i, gamma * i]

        return odeint(rhs, [s0, i0, r0], t)

    def fit_sir(self, observed_I, observed_R, population):
        """Fit beta and gamma of the SIR model to observed I and R series.

        Args:
            observed_I: infectious counts per day (day 0 is the first element).
            observed_R: cumulative removed counts per day.
            population: total population N.

        Returns:
            EstimationResult with fitted_sigma = NaN (not applicable to SIR).
        """
        infected, removed = self._validate_series(observed_I, observed_R, population)
        t = np.arange(infected.size, dtype=float)
        scale = max(np.max(np.abs(infected)), np.max(np.abs(removed)), 1.0)

        def residuals(params):
            beta, gamma = params
            traj = self._sir_trajectory(beta, gamma, population,
                                        infected[0], removed[0], t)
            res = np.concatenate([(traj[:, 1] - infected) / scale,
                                  (traj[:, 2] - removed) / scale])
            return np.nan_to_num(res, nan=1e3, posinf=1e3, neginf=-1e3)

        starts = [(0.1, 0.05), (0.5, 0.1), (0.05, 0.02), (1.0, 0.2)]
        (beta, gamma), _ = self._optimize(residuals, starts,
                                          (PARAMETER_UPPER_BOUND, PARAMETER_UPPER_BOUND))
        traj = self._sir_trajectory(beta, gamma, population, infected[0], removed[0], t)
        error = self._rmse(traj[:, 1], infected)
        return EstimationResult(float(beta), float(gamma), float("nan"), error,
                                "SIR", self.method)

    # ------------------------------------------------------------------ SEIR
    @staticmethod
    def _seir_trajectory(beta, sigma, gamma, population, e0, i0, r0, t):
        s0 = max(population - e0 - i0 - r0, 0.0)

        def rhs(y, _t):
            s, e, i, _r = y
            new = beta * s * i / population
            return [-new, new - sigma * e, sigma * e - gamma * i, gamma * i]

        return odeint(rhs, [s0, e0, i0, r0], t)

    def fit_seir(self, observed_I, observed_R, population, observed_E=None):
        """Fit beta, sigma and gamma of the SEIR model.

        The fit uses the infectious and removed series; if observed_E is given
        it is included in the residuals as well.  The contact rate is absorbed
        into beta (effective transmission rate).
        """
        infected, removed = self._validate_series(observed_I, observed_R, population)
        exposed = None
        if observed_E is not None:
            exposed = np.asarray(observed_E, dtype=float)
            if exposed.shape != infected.shape:
                raise ValueError("observed E series must match the I series length")
        t = np.arange(infected.size, dtype=float)
        e0 = float(exposed[0]) if exposed is not None else 0.0
        scale = max(np.max(np.abs(infected)), np.max(np.abs(removed)), 1.0)

        def residuals(params):
            beta, sigma, gamma = params
            traj = self._seir_trajectory(beta, sigma, gamma, population, e0,
                                         infected[0], removed[0], t)
            parts = [(traj[:, 2] - infected) / scale, (traj[:, 3] - removed) / scale]
            if exposed is not None:
                parts.append((traj[:, 1] - exposed) / scale)
            res = np.concatenate(parts)
            return np.nan_to_num(res, nan=1e3, posinf=1e3, neginf=-1e3)

        starts = [(0.3, 0.2, 0.1), (0.5, 0.1, 0.05), (0.1, 0.05, 0.02)]
        (beta, sigma, gamma), _ = self._optimize(
            residuals, starts,
            (PARAMETER_UPPER_BOUND, PARAMETER_UPPER_BOUND, PARAMETER_UPPER_BOUND))
        traj = self._seir_trajectory(beta, sigma, gamma, population, e0,
                                     infected[0], removed[0], t)
        error = self._rmse(traj[:, 2], infected)
        return EstimationResult(float(beta), float(gamma), float(sigma), error,
                                "SEIR", self.method)


def save_estimation_report(results, path, method="least_squares"):
    """Write fitted parameters and errors of several models to a text file."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    lines = ["Parameter estimation results", f"Optimisation method: {method}", ""]
    for result in results:
        r0 = (result.fitted_beta / result.fitted_gamma
              if result.fitted_gamma > 0 else float("inf"))
        sigma_text = (f"{result.fitted_sigma:.6f}"
                      if not math.isnan(result.fitted_sigma) else "not applicable")
        lines.extend([
            f"Model: {result.model_name}",
            f"fitted_beta: {result.fitted_beta:.6f}",
            f"fitted_gamma: {result.fitted_gamma:.6f}",
            f"fitted_sigma: {sigma_text}",
            f"fitted_R0 (beta/gamma): {r0:.4f}",
            f"error (RMSE of infectious counts): {result.error:.4f}",
            "",
        ])
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return path
