"""Parameter estimation for the SIR and SEIR models fitted to observed series.

The fit minimises the mean squared residual between model and observed
active-infectious (I) and cumulative-recovered (R) series, optimising
log-parameters with multi-start local search (scipy.optimize.minimize).
"""

import math
import os
from dataclasses import dataclass
from typing import Optional

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import minimize


@dataclass
class ParameterEstimationResult:
    """Fitted parameters and goodness-of-fit for one model."""

    model: str
    estimatedBeta: float
    estimatedGamma: float
    estimatedSigma: Optional[float]
    fitError: float
    converged: bool


def _sir_rhs(y, _t, beta, gamma, population):
    S, I, _R = y
    infection = beta * S * I / population
    return [-infection, infection - gamma * I, gamma * I]


def _seir_rhs(y, _t, beta, sigma, gamma, population):
    S, E, I, _R = y
    force = beta * S * I / population
    return [-force, force - sigma * E, sigma * E - gamma * I, gamma * I]


def _as_series(values, name):
    arr = np.asarray(values, dtype=float)
    if arr.ndim != 1 or arr.size < 3:
        raise ValueError(f"{name} must be a 1-D series with at least 3 points")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contains non-finite values")
    return arr


class ParameterEstimator:
    """Fits SIR and SEIR parameters to observed data."""

    SUPPORTED_ALGORITHMS = ("Nelder-Mead", "Powell")

    def __init__(self, algorithm="Nelder-Mead", maxIterations=2000, tolerance=1e-8):
        if algorithm not in self.SUPPORTED_ALGORITHMS:
            raise ValueError(f"unsupported algorithm {algorithm!r}; "
                             f"choose from {self.SUPPORTED_ALGORITHMS}")
        if maxIterations <= 0:
            raise ValueError("maxIterations must be positive")
        if tolerance <= 0:
            raise ValueError("tolerance must be positive")
        self.algorithm = algorithm
        self.maxIterations = int(maxIterations)
        self.tolerance = float(tolerance)

    def _minimize(self, loss, starts):
        """Run the optimiser from several starting points; return the best result."""
        best = None
        for x0 in starts:
            if self.algorithm == "Powell":
                options = {"maxiter": self.maxIterations, "xtol": self.tolerance,
                           "ftol": self.tolerance}
            else:
                options = {"maxiter": self.maxIterations, "xatol": self.tolerance,
                           "fatol": self.tolerance}
            result = minimize(loss, x0, method=self.algorithm, options=options)
            if best is None or result.fun < best.fun:
                best = result
        return best

    def fit_sir(self, observed_I, observed_R, N):
        """Fit beta and gamma of the SIR model.

        Args:
            observed_I: active infectious series (day 0..T).
            observed_R: cumulative recovered series (day 0..T).
            N: total population.
        """
        I_obs = _as_series(observed_I, "observed_I")
        R_obs = _as_series(observed_R, "observed_R")
        if I_obs.size != R_obs.size:
            raise ValueError("observed_I and observed_R must have the same length")
        if N <= 0:
            raise ValueError("population N must be positive")
        t = np.arange(I_obs.size, dtype=float)
        I0, R0 = float(I_obs[0]), float(R_obs[0])
        S0 = float(N) - I0 - R0
        if S0 <= 0:
            raise ValueError("initial susceptible count must be positive")
        scale = max(float(np.mean(I_obs + R_obs)), 1.0)

        def simulate(params):
            beta, gamma = np.exp(params)
            return odeint(_sir_rhs, [S0, I0, R0], t, args=(beta, gamma, float(N)))

        def loss(params):
            sol = simulate(params)
            if not np.all(np.isfinite(sol)):
                return 1e12
            resid = np.concatenate([sol[:, 1] - I_obs, sol[:, 2] - R_obs]) / scale
            return float(np.mean(resid ** 2))

        starts = [np.log([0.1, 0.1]), np.log([0.3, 0.1]), np.log([0.6, 0.2])]
        best = self._minimize(loss, starts)
        beta, gamma = np.exp(best.x)
        sol = simulate(best.x)
        resid = np.concatenate([sol[:, 1] - I_obs, sol[:, 2] - R_obs])
        rmse = float(math.sqrt(float(np.mean(resid ** 2))))
        return ParameterEstimationResult(
            model="SIR",
            estimatedBeta=float(beta),
            estimatedGamma=float(gamma),
            estimatedSigma=None,
            fitError=rmse,
            converged=bool(best.success),
        )

    def fit_seir(self, observed_E, observed_I, observed_R, N):
        """Fit beta (effective, i.e. beta*r), sigma and gamma of the SEIR model."""
        E_obs = _as_series(observed_E, "observed_E")
        I_obs = _as_series(observed_I, "observed_I")
        R_obs = _as_series(observed_R, "observed_R")
        if not (E_obs.size == I_obs.size == R_obs.size):
            raise ValueError("observed series must have the same length")
        if N <= 0:
            raise ValueError("population N must be positive")
        t = np.arange(I_obs.size, dtype=float)
        E0, I0, R0 = float(E_obs[0]), float(I_obs[0]), float(R_obs[0])
        S0 = float(N) - E0 - I0 - R0
        if S0 <= 0:
            raise ValueError("initial susceptible count must be positive")
        scale = max(float(np.mean(I_obs + R_obs)), 1.0)

        def simulate(params):
            beta, sigma, gamma = np.exp(params)
            return odeint(_seir_rhs, [S0, E0, I0, R0], t,
                          args=(beta, sigma, gamma, float(N)))

        def loss(params):
            sol = simulate(params)
            if not np.all(np.isfinite(sol)):
                return 1e12
            resid = np.concatenate([sol[:, 2] - I_obs, sol[:, 3] - R_obs]) / scale
            return float(np.mean(resid ** 2))

        starts = [np.log([0.3, 0.2, 0.1]), np.log([0.6, 0.1, 0.2]),
                  np.log([1.0, 0.3, 0.15])]
        best = self._minimize(loss, starts)
        beta, sigma, gamma = np.exp(best.x)
        sol = simulate(best.x)
        resid = np.concatenate([sol[:, 2] - I_obs, sol[:, 3] - R_obs])
        rmse = float(math.sqrt(float(np.mean(resid ** 2))))
        return ParameterEstimationResult(
            model="SEIR",
            estimatedBeta=float(beta),
            estimatedGamma=float(gamma),
            estimatedSigma=float(sigma),
            fitError=rmse,
            converged=bool(best.success),
        )


def write_estimation_report(results, path, description=""):
    """Write fitted parameters and errors to a text file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("Parameter estimation results\n")
        handle.write("=" * 40 + "\n")
        if description:
            handle.write(f"Data: {description}\n")
        handle.write("\n")
        for result in results:
            handle.write(f"Model: {result.model}\n")
            handle.write(f"  estimated beta  : {result.estimatedBeta:.6f}\n")
            handle.write(f"  estimated gamma : {result.estimatedGamma:.6f}\n")
            if result.estimatedSigma is not None:
                handle.write(f"  estimated sigma : {result.estimatedSigma:.6f}\n")
                handle.write(f"  R0 = beta*r/gamma (r=1 effective): "
                             f"{result.estimatedBeta / result.estimatedGamma:.4f}\n")
            else:
                handle.write(f"  R0 = beta/gamma : "
                             f"{result.estimatedBeta / result.estimatedGamma:.4f}\n")
            handle.write(f"  fit error (RMSE): {result.fitError:.4f}\n")
            handle.write(f"  converged       : {result.converged}\n\n")
    return path
