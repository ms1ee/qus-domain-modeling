"""Least-squares parameter estimation for the SI, SIR and SEIR models."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Dict, List

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares

logger = logging.getLogger(__name__)


@dataclass
class ParameterEstimate:
    """A fitted parameter with its standard error."""

    parameterName: str
    fittedValue: float
    error: float

    @property
    def relativeError(self) -> float:
        """Standard error divided by the fitted value (nan if the value is zero)."""
        if self.fittedValue == 0:
            return float("nan")
        return abs(self.error / self.fittedValue)


@dataclass
class FitResult:
    """Outcome of fitting one model to observed data."""

    model: str
    estimates: List[ParameterEstimate] = field(default_factory=list)
    rmse: float = float("nan")
    success: bool = False
    message: str = ""
    predicted: Dict[str, np.ndarray] = field(default_factory=dict)

    def value(self, name: str) -> float:
        """Fitted value of a named parameter (nan if absent)."""
        for estimate in self.estimates:
            if estimate.parameterName == name:
                return estimate.fittedValue
        return float("nan")


def _si_rhs(y, t, k, n_pop):
    S, I = y
    new = k * S * I / n_pop
    return [-new, new]


def _sir_rhs(y, t, beta, gamma, n_pop):
    S, I, R = y
    new = beta * S * I / n_pop
    return [-new, new - gamma * I, gamma * I]


def _seir_rhs(y, t, beta, sigma, gamma, n_pop):
    S, E, I, R = y
    force = beta * S * I / n_pop
    return [-force, force - sigma * E, sigma * E - gamma * I, gamma * I]


def _covariance_errors(res) -> np.ndarray:
    """Standard errors from the Jacobian at the solution."""
    n_obs = res.fun.size
    n_par = res.x.size
    dof = max(n_obs - n_par, 1)
    sigma2 = 2.0 * res.cost / dof
    try:
        cov = np.linalg.pinv(res.jac.T @ res.jac) * sigma2
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except (np.linalg.LinAlgError, ValueError):
        return np.full(n_par, np.nan)


def _fit(model_name, names, residual, x0, lower, upper, predict) -> FitResult:
    """Run a bounded least-squares fit and package the result."""
    try:
        res = least_squares(residual, x0, bounds=(lower, upper), x_scale="jac")
    except Exception as exc:  # convergence or numerical failure
        logger.error("%s fit failed: %s", model_name, exc)
        return FitResult(model=model_name, message=str(exc))
    errors = _covariance_errors(res)
    estimates = [ParameterEstimate(n, float(v), float(e))
                 for n, v, e in zip(names, res.x, errors)]
    rmse = float(np.sqrt(np.mean(res.fun ** 2)))
    predicted = predict(res.x)
    logger.info("%s fit: %s, RMSE=%.4f", model_name,
                ", ".join(f"{e.parameterName}={e.fittedValue:.5f}" for e in estimates), rmse)
    return FitResult(model_name, estimates, rmse, bool(res.success),
                     str(res.message), predicted)


def fit_si(time, I_obs, population: float) -> FitResult:
    """Fit the effective contact coefficient beta*r of the SI model to infected counts."""
    time = np.asarray(time, dtype=float)
    I_obs = np.asarray(I_obs, dtype=float)
    I0 = max(float(I_obs[0]), 1.0)
    S0 = population - I0

    def simulate(k):
        return odeint(_si_rhs, [S0, I0], time, args=(k, population))

    def residual(p):
        return simulate(p[0])[:, 1] - I_obs

    def predict(p):
        sol = simulate(p[0])
        return {"S": sol[:, 0], "I": sol[:, 1]}

    return _fit("SI", ["beta_r"], residual, [0.1], [0.0], [10.0], predict)


def fit_sir(time, I_obs, R_obs, population: float) -> FitResult:
    """Fit beta and gamma of the SIR model to infected and recovered counts."""
    time = np.asarray(time, dtype=float)
    I_obs = np.asarray(I_obs, dtype=float)
    R_obs = np.asarray(R_obs, dtype=float)
    I0 = max(float(I_obs[0]), 1.0)
    R0 = float(R_obs[0])
    S0 = population - I0 - R0

    def simulate(beta, gamma):
        return odeint(_sir_rhs, [S0, I0, R0], time, args=(beta, gamma, population))

    def residual(p):
        sol = simulate(p[0], p[1])
        return np.concatenate([sol[:, 1] - I_obs, sol[:, 2] - R_obs])

    def predict(p):
        sol = simulate(p[0], p[1])
        return {"S": sol[:, 0], "I": sol[:, 1], "R": sol[:, 2]}

    return _fit("SIR", ["beta", "gamma"], residual, [0.2, 0.1],
                [0.0, 0.0], [5.0, 5.0], predict)


def fit_seir(time, E_obs, I_obs, R_obs, population: float) -> FitResult:
    """Fit beta, sigma and gamma of the SEIR model to infected and recovered counts."""
    time = np.asarray(time, dtype=float)
    E_obs = np.asarray(E_obs, dtype=float)
    I_obs = np.asarray(I_obs, dtype=float)
    R_obs = np.asarray(R_obs, dtype=float)
    E0 = max(float(E_obs[0]), 0.0)
    I0 = max(float(I_obs[0]), 1.0)
    R0 = float(R_obs[0])
    S0 = population - E0 - I0 - R0

    def simulate(beta, sigma, gamma):
        return odeint(_seir_rhs, [S0, E0, I0, R0], time,
                      args=(beta, sigma, gamma, population))

    def residual(p):
        sol = simulate(p[0], p[1], p[2])
        return np.concatenate([sol[:, 2] - I_obs, sol[:, 3] - R_obs])

    def predict(p):
        sol = simulate(p[0], p[1], p[2])
        return {"S": sol[:, 0], "E": sol[:, 1], "I": sol[:, 2], "R": sol[:, 3]}

    return _fit("SEIR", ["beta", "sigma", "gamma"], residual, [0.3, 0.2, 0.1],
                [0.0, 0.0, 0.0], [5.0, 5.0, 5.0], predict)


def estimate_parameters(time, states: Dict[str, np.ndarray], population: float) -> Dict[str, FitResult]:
    """Fit SI, SIR and SEIR models to daily S, E, I, R series. Failures are isolated."""
    fits: Dict[str, FitResult] = {}
    attempts = {
        "SI": lambda: fit_si(time, states["I"], population),
        "SIR": lambda: fit_sir(time, states["I"], states["R"], population),
        "SEIR": lambda: fit_seir(time, states["E"], states["I"], states["R"], population),
    }
    for name, attempt in attempts.items():
        try:
            fits[name] = attempt()
        except Exception as exc:
            logger.error("Estimation for %s failed: %s", name, exc)
            fits[name] = FitResult(model=name, message=str(exc))
    return fits
