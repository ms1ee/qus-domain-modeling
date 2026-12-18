"""Parameter estimation for the SI, SIR and SEIR models fitted to daily epidemic series."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import least_squares, minimize

from models.common import rk4_integrate

logger = logging.getLogger(__name__)

FIT_DT = 0.5  # integration step used while fitting (days)


@dataclass
class EstimationResult:
    """Fitted value and standard error of one parameter."""

    parameter_name: str
    fitted_value: float
    error: float


@dataclass
class FitResult:
    """Outcome of fitting one model to the observed series."""

    model_name: str
    estimates: list = field(default_factory=list)
    rmse: float = float("nan")
    success: bool = False
    fitted: dict = field(default_factory=dict)
    method: str = ""


class ParameterEstimator:
    """Fits SI, SIR and SEIR parameters by least squares or Nelder-Mead."""

    METHODS = ("least_squares", "nelder_mead")

    def __init__(self, method: str = "least_squares", tolerance: float = 1e-8,
                 max_iterations: int = 500):
        if method not in self.METHODS:
            raise ValueError(f"method must be one of {self.METHODS}, got {method!r}")
        if not tolerance > 0:
            raise ValueError("tolerance must be positive")
        if int(max_iterations) < 1:
            raise ValueError("max_iterations must be at least 1")
        self.method = method
        self.tolerance = float(tolerance)
        self.max_iterations = int(max_iterations)

    # ---------------------------------------------------------------- simulators
    @staticmethod
    def _simulate(model_name: str, p: dict, obs: dict, population: float) -> dict:
        n = population
        days = len(obs["I"]) - 1
        if model_name == "SI":
            i0 = obs["I"][0]
            y0 = [max(n - i0, 0.0), i0]

            def deriv(_t, y):
                new = p["beta_eff"] * y[0] * y[1] / n
                return np.array([-new, new])

            out = rk4_integrate(deriv, y0, days, FIT_DT)
            return {"I": out[:, 1]}
        if model_name == "SIR":
            i0, r0 = obs["I"][0], obs["R"][0]
            y0 = [max(n - i0 - r0, 0.0), i0, r0]

            def deriv(_t, y):
                new = p["beta"] * y[0] * y[1] / n
                return np.array([-new, new - p["gamma"] * y[1], p["gamma"] * y[1]])

            out = rk4_integrate(deriv, y0, days, FIT_DT)
            return {"I": out[:, 1], "R": out[:, 2]}
        if model_name == "SEIR":
            e0, i0, r0 = obs["E"][0], obs["I"][0], obs["R"][0]
            y0 = [max(n - e0 - i0 - r0, 0.0), e0, i0, r0]

            def deriv(_t, y):
                new = p["beta_eff"] * y[0] * y[2] / n
                return np.array([
                    -new,
                    new - p["sigma"] * y[1],
                    p["sigma"] * y[1] - p["gamma"] * y[2],
                    p["gamma"] * y[2],
                ])

            out = rk4_integrate(deriv, y0, days, FIT_DT)
            return {"I": out[:, 2], "R": out[:, 3]}
        raise ValueError(f"unknown model {model_name}")

    # ----------------------------------------------------------------- optimiser
    def _optimise(self, residual, x0, lower, upper):
        if self.method == "least_squares":
            res = least_squares(
                residual, x0, bounds=(lower, upper),
                xtol=self.tolerance, ftol=self.tolerance, gtol=self.tolerance,
                max_nfev=self.max_iterations,
            )
            return res.x, bool(res.success)
        res = minimize(
            lambda theta: float(np.sum(residual(theta) ** 2)),
            x0, method="Nelder-Mead", bounds=list(zip(lower, upper)),
            options={"xatol": self.tolerance, "fatol": self.tolerance,
                     "maxiter": self.max_iterations},
        )
        return res.x, bool(res.success)

    @staticmethod
    def _standard_errors(residual, theta) -> np.ndarray:
        """Approximate standard errors from the finite-difference Jacobian."""
        theta = np.asarray(theta, dtype=float)
        base = residual(theta)
        n_obs, n_par = base.size, theta.size
        jac = np.zeros((n_obs, n_par))
        for j in range(n_par):
            step = 1e-6 * max(abs(theta[j]), 1e-3)
            shifted = theta.copy()
            shifted[j] += step
            jac[:, j] = (residual(shifted) - base) / step
        dof = max(n_obs - n_par, 1)
        sigma2 = float(base @ base) / dof
        cov = np.linalg.pinv(jac.T @ jac) * sigma2
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))

    def _fit(self, model_name, names, x0, lower, upper, residual_keys, obs_all, population):
        obs = {k: np.asarray(obs_all[k], dtype=float) for k in ("E", "I", "R") if k in obs_all}
        lengths = {len(v) for v in obs.values()}
        if len(lengths) != 1 or min(lengths) < 3:
            raise ValueError("observed series must have equal length of at least 3 points")
        scales = {k: max(float(np.max(np.abs(obs[k]))), 1.0) for k in residual_keys}

        def residual(theta):
            pred = self._simulate(model_name, dict(zip(names, theta)), obs, population)
            return np.concatenate([(pred[k] - obs[k]) / scales[k] for k in residual_keys])

        theta, success = self._optimise(residual, np.asarray(x0, float),
                                        np.asarray(lower, float), np.asarray(upper, float))
        errors = self._standard_errors(residual, theta)
        fitted = self._simulate(model_name, dict(zip(names, theta)), obs, population)
        rmse = float(np.sqrt(np.mean((fitted["I"] - obs["I"]) ** 2)))
        estimates = [EstimationResult(n, float(v), float(e))
                     for n, v, e in zip(names, theta, errors)]
        return FitResult(model_name, estimates, rmse, success, fitted, self.method)

    # ------------------------------------------------------------------- public
    def fit_si(self, observed: dict, population: float) -> FitResult:
        """Fit the effective transmission rate beta_eff = beta * r of the SI model to I(t)."""
        return self._fit("SI", ["beta_eff"], [0.1], [1e-6], [10.0], ["I"], observed, population)

    def fit_sir(self, observed: dict, population: float) -> FitResult:
        """Fit beta and gamma of the SIR model to I(t) and R(t)."""
        return self._fit("SIR", ["beta", "gamma"], [0.3, 0.1], [1e-6, 1e-6], [5.0, 5.0],
                         ["I", "R"], observed, population)

    def fit_seir(self, observed: dict, population: float) -> FitResult:
        """Fit beta_eff = beta * r, sigma and gamma of the SEIR model to I(t) and R(t)."""
        return self._fit("SEIR", ["beta_eff", "sigma", "gamma"], [0.5, 0.2, 0.1],
                         [1e-6, 1e-3, 1e-6], [10.0, 5.0, 5.0], ["I", "R"], observed, population)

    def fit_all(self, series: dict, population: float) -> dict:
        """Fit all three models. Failures are logged and the model is omitted."""
        observed = {k: series[k] for k in ("E", "I", "R")}
        fits = {}
        for name, method in (("SI", self.fit_si), ("SIR", self.fit_sir), ("SEIR", self.fit_seir)):
            try:
                fits[name] = method(observed, population)
            except Exception:  # noqa: BLE001 - keep other models usable
                logger.exception("parameter estimation failed for %s", name)
        return fits
