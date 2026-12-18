"""Parameter estimation for SI, SIR and SEIR models fitted to observed data.

Two algorithms are supported: multi-start bounded least squares (trust-region
reflective, with standard errors from the Jacobian) and Nelder-Mead simplex
minimisation of the sum of squared residuals.
"""

import logging
import math
import os
import warnings

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares, minimize

from models.base import as_float
from utils import write_text

logger = logging.getLogger(__name__)


# ----------------------------------------------------------- ODE simulators
def _si_rhs(y, _t, beta_eff, population):
    susceptible, infected = y
    new = beta_eff * susceptible * infected / population
    return [-new, new]


def _sir_rhs(y, _t, beta, gamma, population):
    susceptible, infected, _ = y
    new = beta * susceptible * infected / population
    return [-new, new - gamma * infected, gamma * infected]


def _seir_rhs(y, _t, beta_eff, sigma, gamma, population):
    susceptible, exposed, infected, _ = y
    new = beta_eff * susceptible * infected / population
    return [-new, new - sigma * exposed, sigma * exposed - gamma * infected, gamma * infected]


def simulate_si(beta_eff, population, i0, days):
    """Daily SI trajectory; columns are S, I."""
    t = np.arange(days + 1, dtype=float)
    return odeint(_si_rhs, [population - i0, i0], t, args=(beta_eff, population))


def simulate_sir(beta, gamma, population, i0, r0, days):
    """Daily SIR trajectory; columns are S, I, R."""
    t = np.arange(days + 1, dtype=float)
    return odeint(_sir_rhs, [population - i0 - r0, i0, r0], t, args=(beta, gamma, population))


def simulate_seir(beta_eff, sigma, gamma, population, e0, i0, r0, days):
    """Daily SEIR trajectory; columns are S, E, I, R."""
    t = np.arange(days + 1, dtype=float)
    y0 = [population - e0 - i0 - r0, e0, i0, r0]
    return odeint(_seir_rhs, y0, t, args=(beta_eff, sigma, gamma, population))


# ------------------------------------------------------------- estimation
def _standard_errors(jac, fun, n_params):
    """Asymptotic standard errors from the Jacobian (NaN when unavailable)."""
    if jac is None:
        return [float("nan")] * n_params
    dof = max(fun.size - n_params, 1)
    sigma2 = float(np.sum(fun ** 2)) / dof
    try:
        cov = np.linalg.pinv(jac.T @ jac) * sigma2
        return [float(math.sqrt(abs(value))) for value in np.diag(cov)]
    except np.linalg.LinAlgError:
        return [float("nan")] * n_params


class ParameterEstimator:
    """Fit epidemic model parameters to observed daily series."""

    METHODS = ("least_squares", "nelder-mead")

    def __init__(self, N, method="least_squares", max_nfev=2000):
        self.N = as_float("N", N)
        if self.N <= 0:
            raise ValueError("population N must be positive")
        if method not in self.METHODS:
            raise ValueError(f"unknown estimation method '{method}'; choose from {self.METHODS}")
        self.method = method
        self.max_nfev = int(max_nfev)

    @staticmethod
    def _as_series(values, name):
        arr = np.asarray(values, dtype=float).ravel()
        if arr.size < 3:
            raise ValueError(f"'{name}' needs at least 3 observations, got {arr.size}")
        if not np.all(np.isfinite(arr)):
            raise ValueError(f"'{name}' contains non-finite values")
        return arr

    def _minimize(self, residual, starts, lower, upper, names):
        """Run the chosen optimiser from every start point and keep the best fit."""
        lower = np.asarray(lower, dtype=float)
        upper = np.asarray(upper, dtype=float)
        margin = 1e-9 * (upper - lower)
        best = None
        for start in starts:
            x0 = np.clip(np.asarray(start, dtype=float), lower + margin, upper - margin)
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    if self.method == "least_squares":
                        res = least_squares(residual, x0, bounds=(lower, upper),
                                            max_nfev=self.max_nfev, x_scale="jac")
                        x, fun, jac = res.x, np.asarray(res.fun, float), res.jac
                        success, message = bool(res.success), str(res.message)
                    else:
                        def objective(p):
                            return float(np.sum(np.asarray(residual(np.clip(p, lower, upper)),
                                                           float) ** 2))
                        res = minimize(objective, x0, method="Nelder-Mead",
                                       options={"maxiter": self.max_nfev,
                                                "xatol": 1e-8, "fatol": 1e-8})
                        x = np.clip(res.x, lower, upper)
                        fun = np.asarray(residual(x), float)
                        jac, success, message = None, bool(res.success), str(res.message)
            except (ValueError, FloatingPointError, RuntimeError, np.linalg.LinAlgError) as exc:
                logger.warning("estimation start %s failed: %s", x0, exc)
                continue
            cost = float(np.sum(fun ** 2))
            if not np.isfinite(cost):
                continue
            if best is None or cost < best["cost"]:
                best = {"x": x, "fun": fun, "jac": jac, "cost": cost,
                        "success": success, "message": message}

        if best is None:
            raise RuntimeError("parameter estimation failed for every starting point")
        fun = best["fun"]
        std_errors = _standard_errors(best["jac"], fun, len(names))
        return {
            "method": self.method,
            "parameters": {name: float(value) for name, value in zip(names, best["x"])},
            "std_errors": {name: value for name, value in zip(names, std_errors)},
            "rmse": float(np.sqrt(np.mean(fun ** 2))),
            "mae": float(np.mean(np.abs(fun))),
            "cost": best["cost"],
            "success": best["success"],
            "message": best["message"],
            "n_obs": int(fun.size),
        }

    def fit_si(self, I_obs):
        """Fit the SI transmission parameter beta_eff = beta*r to infectious counts."""
        i_obs = self._as_series(I_obs, "I_obs")
        i0 = max(i_obs[0], 1.0)
        days = i_obs.size - 1
        population = self.N

        def residual(p):
            return simulate_si(p[0], population, i0, days)[:, 1] - i_obs

        return self._minimize(residual, [[0.05], [0.2], [1.0]], [0.0], [20.0], ["beta_eff"])

    def fit_sir(self, I_obs, R_obs):
        """Fit beta and gamma of the SIR model to infectious and removed counts."""
        i_obs = self._as_series(I_obs, "I_obs")
        r_obs = self._as_series(R_obs, "R_obs")
        if i_obs.size != r_obs.size:
            raise ValueError("I_obs and R_obs must have the same length")
        i0 = max(i_obs[0], 1.0)
        r0 = max(r_obs[0], 0.0)
        days = i_obs.size - 1
        population = self.N

        def residual(p):
            sim = simulate_sir(p[0], p[1], population, i0, r0, days)
            return np.concatenate([sim[:, 1] - i_obs, sim[:, 2] - r_obs])

        fit = self._minimize(residual, [[0.5, 0.1], [0.2, 0.05], [1.0, 0.3]],
                             [0.0, 0.0], [10.0, 5.0], ["beta", "gamma"])
        beta, gamma = fit["parameters"]["beta"], fit["parameters"]["gamma"]
        fit["R0"] = beta / gamma if gamma > 0 else float("inf")
        return fit

    def fit_seir(self, E_obs, I_obs, R_obs):
        """Fit beta_eff, sigma and gamma of the SEIR model to infectious and removed counts."""
        e_obs = self._as_series(E_obs, "E_obs")
        i_obs = self._as_series(I_obs, "I_obs")
        r_obs = self._as_series(R_obs, "R_obs")
        if not (e_obs.size == i_obs.size == r_obs.size):
            raise ValueError("E_obs, I_obs and R_obs must have the same length")
        e0 = max(e_obs[0], 0.0)
        i0 = max(i_obs[0], 1.0)
        r0 = max(r_obs[0], 0.0)
        days = i_obs.size - 1
        population = self.N

        def residual(p):
            sim = simulate_seir(p[0], p[1], p[2], population, e0, i0, r0, days)
            return np.concatenate([sim[:, 2] - i_obs, sim[:, 3] - r_obs])

        fit = self._minimize(residual,
                             [[0.5, 0.2, 0.1], [1.0, 0.1, 0.05], [0.3, 0.3, 0.2]],
                             [0.0, 0.0, 0.0], [20.0, 5.0, 5.0],
                             ["beta_eff", "sigma", "gamma"])
        gamma = fit["parameters"]["gamma"]
        fit["R0"] = fit["parameters"]["beta_eff"] / gamma if gamma > 0 else float("inf")
        return fit


def write_parameter_estimation(path, results, population):
    """Write fitted parameters, standard errors and error metrics to a text file."""
    lines = ["Parameter estimation results",
             f"Population N = {population:g}",
             "Observed data: active infectious cases (I) and removed cases (R); "
             "E is a derived proxy and is not fitted directly.",
             ""]
    for model_name, fit in results.items():
        lines.append(f"[{model_name}] method={fit['method']} success={fit['success']}")
        lines.append(f"  message: {fit['message']}")
        for name, value in fit["parameters"].items():
            se = fit["std_errors"].get(name, float("nan"))
            se_text = f"{se:.4g}" if math.isfinite(se) else "n/a"
            lines.append(f"  {name} = {value:.6g} +/- {se_text}")
        if "R0" in fit:
            r0 = fit["R0"]
            lines.append(f"  R0 = {r0:.4g}" if math.isfinite(r0) else "  R0 = inf")
        lines.append(f"  RMSE = {fit['rmse']:.4f}  MAE = {fit['mae']:.4f}  "
                     f"SSE = {fit['cost'] * 2:.4f}  n_obs = {fit['n_obs']}")
        lines.append("")
    return write_text(path, "\n".join(lines))
