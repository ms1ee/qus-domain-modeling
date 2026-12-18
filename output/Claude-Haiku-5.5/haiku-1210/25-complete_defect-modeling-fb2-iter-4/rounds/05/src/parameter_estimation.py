"""Parameter estimation for the SI, SIR and SEIR models.

Two algorithms are supported: bounded least squares (trust-region
reflective) and bounded Nelder-Mead simplex. Each fit is started from
several initial guesses and the best one is kept. Standard errors come
from the approximate covariance matrix J^T J (residual variance scaled).
"""

import logging
import os
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import least_squares, minimize

from io_utils import write_lines
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

SUPPORTED_METHODS = ("least_squares", "nelder-mead")
SIMULATION_STEP = 0.1
PENALTY = 1e6  # residual used when a trial parameter set cannot be simulated


@dataclass
class EstimationResult:
    """Fitted value and uncertainty of one parameter."""

    parameter_name: str
    fitted_value: float
    error: float
    relative_error_pct: float


@dataclass
class FitOutcome:
    """Result of fitting one model to observed data."""

    model_name: str
    method: str
    estimates: list = field(default_factory=list)
    rmse: float = float("nan")
    evaluations: int = 0
    success: bool = False

    def parameters(self):
        """Return the fitted parameters as a name -> value dict."""
        return {e.parameter_name: e.fitted_value for e in self.estimates}


def initial_infected(value):
    """Initial infectious count used by the fits (at least one person)."""
    return max(float(value), 1.0)


def simulate_si(params, population, contact_rate, initial_cumulative, days):
    """Predict cumulative infections with the SI model."""
    i0 = initial_infected(initial_cumulative)
    model = SIModel({
        "N": float(population), "beta": float(params["beta"]),
        "r": float(contact_rate), "S0": float(population) - i0, "I0": i0,
        "days": int(days), "dt": SIMULATION_STEP,
    })
    return model.run_simulation()["I"]


def simulate_sir(params, population, i0_value, r0_value, days):
    """Predict active infections and removals with the SIR model."""
    i0 = initial_infected(i0_value)
    r0 = max(float(r0_value), 0.0)
    model = SIRModel({
        "N": float(population), "beta": float(params["beta"]),
        "gamma": float(params["gamma"]),
        "S0": float(population) - i0 - r0, "I0": i0, "R0": r0,
        "days": int(days), "dt": SIMULATION_STEP,
    })
    out = model.run_simulation()
    return out["I"], out["R"]


def simulate_seir(params, population, i0_value, r0_value, days):
    """Predict active infections and removals with the SEIR model (E0 = 0)."""
    i0 = initial_infected(i0_value)
    r0 = max(float(r0_value), 0.0)
    model = SEIRModel({
        "N": float(population), "beta": float(params["beta"]),
        "sigma": float(params["sigma"]), "gamma": float(params["gamma"]),
        "S0": float(population) - i0 - r0, "E0": 0.0, "I0": i0, "R0": r0,
        "days": int(days), "dt": SIMULATION_STEP,
    })
    out = model.run_simulation()
    return out["I"], out["R"]


def _scale_of(*arrays):
    """Scale factor that normalises residuals of differing magnitudes."""
    return max(float(np.max(np.abs(np.concatenate(arrays)))), 1.0)


def _numerical_jacobian(fn, x, lower, upper):
    """Central finite-difference Jacobian respecting the bounds."""
    base = fn(x)
    jac = np.zeros((base.size, x.size))
    for k in range(x.size):
        h = 1e-6 * max(abs(x[k]), 1e-6)
        hi = min(x[k] + h, upper[k])
        lo = max(x[k] - h, lower[k])
        if hi <= lo:
            continue
        x_hi = x.copy()
        x_hi[k] = hi
        x_lo = x.copy()
        x_lo[k] = lo
        jac[:, k] = (fn(x_hi) - fn(x_lo)) / (hi - lo)
    return jac


def _standard_errors(jac, residual):
    """Approximate standard errors of the parameters from J^T J."""
    n_params = jac.shape[1]
    dof = max(residual.size - n_params, 1)
    s2 = float(np.sum(residual ** 2)) / dof
    try:
        cov = np.linalg.pinv(jac.T @ jac) * s2
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        return np.full(n_params, np.nan)


def _relative_error(value, error):
    if value == 0 or not np.isfinite(error):
        return float("nan")
    return 100.0 * abs(error / value)


class ParameterEstimator:
    """Fit SI, SIR and SEIR models to observed epidemic data."""

    def __init__(self, method="least_squares", max_iterations=500,
                 convergence_tolerance=1e-8):
        if method not in SUPPORTED_METHODS:
            raise ValueError(f"method must be one of {SUPPORTED_METHODS}")
        if int(max_iterations) <= 0:
            raise ValueError("max_iterations must be positive")
        if convergence_tolerance <= 0:
            raise ValueError("convergence_tolerance must be positive")
        self.method = method
        self.max_iterations = int(max_iterations)
        self.convergence_tolerance = float(convergence_tolerance)

    @staticmethod
    def _check_series(*series):
        arrays = [np.asarray(s, dtype=float) for s in series]
        n = arrays[0].size
        if n < 4:
            raise ValueError("at least 4 observations are required")
        for arr in arrays:
            if arr.size != n:
                raise ValueError("observed series must have equal length")
            if not np.all(np.isfinite(arr)):
                raise ValueError("observed series contain non-finite values")
        return arrays

    def fit_si(self, observed_cumulative, population, contact_rate):
        """Fit the SI transmission rate beta to cumulative infections."""
        (obs,) = self._check_series(observed_cumulative)
        n = obs.size
        population = float(population)
        scale = _scale_of(obs)

        def residual(x):
            try:
                pred = simulate_si({"beta": x[0]}, population, contact_rate,
                                   obs[0], n - 1)
            except ValueError:
                return np.full(n, PENALTY)
            return (pred - obs) / scale

        return self._fit("SI", ["beta"], [0.01], [1e-6], [1.0],
                         residual, scale)

    def fit_sir(self, observed_I, observed_R, population):
        """Fit beta and gamma of the SIR model to I and R observations."""
        obs_i, obs_r = self._check_series(observed_I, observed_R)
        n = obs_i.size
        population = float(population)
        scale = _scale_of(obs_i, obs_r)

        def residual(x):
            params = {"beta": x[0], "gamma": x[1]}
            try:
                pred_i, pred_r = simulate_sir(params, population, obs_i[0],
                                              obs_r[0], n - 1)
            except ValueError:
                return np.full(2 * n, PENALTY)
            return np.concatenate([pred_i - obs_i, pred_r - obs_r]) / scale

        return self._fit("SIR", ["beta", "gamma"], [0.2, 0.1],
                         [1e-6, 1e-6], [5.0, 5.0], residual, scale)

    def fit_seir(self, observed_I, observed_R, population):
        """Fit beta, sigma and gamma of the SEIR model to I and R observations."""
        obs_i, obs_r = self._check_series(observed_I, observed_R)
        n = obs_i.size
        population = float(population)
        scale = _scale_of(obs_i, obs_r)

        def residual(x):
            params = {"beta": x[0], "sigma": x[1], "gamma": x[2]}
            try:
                pred_i, pred_r = simulate_seir(params, population, obs_i[0],
                                               obs_r[0], n - 1)
            except ValueError:
                return np.full(2 * n, PENALTY)
            return np.concatenate([pred_i - obs_i, pred_r - obs_r]) / scale

        return self._fit("SEIR", ["beta", "sigma", "gamma"],
                         [0.3, 0.2, 0.1], [1e-6, 1e-6, 1e-6],
                         [5.0, 5.0, 5.0], residual, scale)

    def _fit(self, model_name, names, x0, lower, upper, residual, scale):
        """Run the optimiser from several starts and build a FitOutcome."""
        lower = np.asarray(lower, dtype=float)
        upper = np.asarray(upper, dtype=float)
        x0 = np.clip(np.asarray(x0, dtype=float), lower, upper)
        starts = [x0,
                  np.clip(0.5 * x0, lower, upper),
                  np.clip(2.0 * x0, lower, upper)]
        tol = self.convergence_tolerance
        best = None
        evaluations = 0
        for start in starts:
            try:
                if self.method == "least_squares":
                    res = least_squares(residual, start,
                                        bounds=(lower, upper),
                                        xtol=tol, ftol=tol, gtol=tol,
                                        max_nfev=self.max_iterations)
                else:
                    res = minimize(
                        lambda z: float(np.sum(residual(z) ** 2)), start,
                        method="Nelder-Mead",
                        bounds=list(zip(lower.tolist(), upper.tolist())),
                        options={"maxiter": self.max_iterations,
                                 "xatol": tol, "fatol": tol})
                x_hat = np.asarray(res.x, dtype=float)
                evaluations += int(res.nfev)
                ok = bool(res.success)
            except (ValueError, np.linalg.LinAlgError) as exc:
                logger.warning("%s fit from start %s failed: %s",
                               model_name, start, exc)
                continue
            cost = float(np.sum(residual(x_hat) ** 2))
            if best is None or cost < best[0]:
                best = (cost, x_hat, ok)
        if best is None:
            raise RuntimeError(
                f"{model_name} parameter estimation failed for all starts")
        _, x_hat, ok = best
        resid = residual(x_hat)
        jac = _numerical_jacobian(residual, x_hat, lower, upper)
        errors = _standard_errors(jac, resid)
        rmse = float(np.sqrt(np.mean((resid * scale) ** 2)))
        estimates = [
            EstimationResult(name, float(value), float(error),
                             _relative_error(float(value), float(error)))
            for name, value, error in zip(names, x_hat, errors)
        ]
        return FitOutcome(model_name=model_name, method=self.method,
                          estimates=estimates, rmse=rmse,
                          evaluations=evaluations, success=ok)


def write_parameter_report(outcomes, path, metadata=None):
    """Write fitted parameters, standard errors and fit statistics."""
    lines = ["PARAMETER ESTIMATION RESULTS", "=" * 60]
    for key, value in (metadata or {}).items():
        lines.append(f"{key}: {value}")
    for outcome in outcomes:
        lines += [
            "",
            f"Model: {outcome.model_name}",
            f"Method: {outcome.method}",
            f"Converged: {outcome.success}",
            f"Function evaluations: {outcome.evaluations}",
            f"RMSE (cases): {outcome.rmse:.4f}",
            f"{'parameter':<12}{'fitted':>16}{'std_error':>16}{'rel_error_%':>14}",
        ]
        for est in outcome.estimates:
            lines.append(f"{est.parameter_name:<12}{est.fitted_value:>16.6g}"
                         f"{est.error:>16.6g}{est.relative_error_pct:>14.4f}")
        params = outcome.parameters()
        if "beta" in params and "gamma" in params and params["gamma"] > 0:
            lines.append(f"Derived R0 = beta/gamma: "
                         f"{params['beta'] / params['gamma']:.4f}")
    write_lines(path, lines)
    return path
