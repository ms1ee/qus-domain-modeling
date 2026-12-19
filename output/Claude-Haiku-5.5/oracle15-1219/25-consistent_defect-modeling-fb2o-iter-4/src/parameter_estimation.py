"""Parameter estimation for SI, SIR and SEIR models fitted to observed data.

Parameters are optimised in log-space so that they stay positive. Several
starting points are tried and the best fit is kept.
"""

import itertools
import logging
import math
import os
from dataclasses import dataclass

import numpy as np
from scipy.optimize import least_squares, minimize

from models.common import clip_non_negative, integrate_ode

logger = logging.getLogger(__name__)

SUPPORTED_METHODS = ("least_squares", "nelder-mead")


@dataclass
class EstimationResult:
    """Fitted parameters and fit errors for one model."""

    model_name: str
    fitted_beta: float
    fitted_gamma: float
    fitted_sigma: float
    error: float
    mae: float
    method: str
    success: bool


def predict_si(beta, N, S0, I0, days):
    """Simulate the SI model with an effective transmission rate beta."""
    def rhs(_t, y):
        S, I = y
        new = beta * S * I / N
        return [-new, new]

    traj = integrate_ode(rhs, [float(S0), float(I0)], int(days), 1.0)
    traj = clip_non_negative(traj)
    return {"S": traj[:, 0], "I": traj[:, 1]}


def predict_sir(beta, gamma, N, S0, I0, R0, days):
    """Simulate the SIR model."""
    def rhs(_t, y):
        S, I, _R = y
        infection = beta * S * I / N
        return [-infection, infection - gamma * I, gamma * I]

    traj = clip_non_negative(integrate_ode(rhs, [float(S0), float(I0), float(R0)],
                                           int(days), 1.0))
    return {"S": traj[:, 0], "I": traj[:, 1], "R": traj[:, 2]}


def predict_seir(beta, sigma, gamma, N, S0, E0, I0, R0, days):
    """Simulate the SEIR model with an effective transmission rate beta."""
    def rhs(_t, y):
        S, E, I, _R = y
        force = beta * S * I / N
        return [-force, force - sigma * E, sigma * E - gamma * I, gamma * I]

    traj = clip_non_negative(integrate_ode(rhs, [float(S0), float(E0), float(I0), float(R0)],
                                           int(days), 1.0))
    return {"S": traj[:, 0], "E": traj[:, 1], "I": traj[:, 2], "R": traj[:, 3]}


def _as_array(values):
    arr = np.asarray(values, dtype=float)
    if arr.ndim != 1 or len(arr) < 3:
        raise ValueError("at least three observations are required for estimation")
    if not np.all(np.isfinite(arr)):
        raise ValueError("observations contain non-finite values")
    return arr


def _guard(residual_fn, n_out):
    """Wrap a residual function so solver failures give large finite residuals."""
    def wrapped(params):
        try:
            values = np.asarray(residual_fn(params), dtype=float)
        except (RuntimeError, ValueError, OverflowError, FloatingPointError):
            return np.full(n_out, 1e3)
        return np.where(np.isfinite(values), values, 1e3)
    return wrapped


def _error_metrics(pred, obs):
    diff = np.asarray(pred, dtype=float) - np.asarray(obs, dtype=float)
    return float(np.sqrt(np.mean(diff ** 2))), float(np.mean(np.abs(diff)))


def _fmt(value):
    if value is None or not math.isfinite(value):
        return "n/a"
    return f"{value:.6g}"


class ParameterEstimator:
    """Fits model parameters to observed active-case (I) and recovered (R) series."""

    def __init__(self, method="least_squares", max_iterations=500, tolerance=1e-10):
        method = str(method).lower()
        if method not in SUPPORTED_METHODS:
            raise ValueError(f"unsupported estimation method '{method}'; "
                             f"choose from {SUPPORTED_METHODS}")
        if int(max_iterations) <= 0:
            raise ValueError("max_iterations must be positive")
        if tolerance <= 0:
            raise ValueError("tolerance must be positive")
        self.method = method
        self.max_iterations = int(max_iterations)
        self.tolerance = float(tolerance)

    def _minimize(self, residual_fn, starts):
        """Run the optimiser from every start; return (x, cost, success) of the best run."""
        best = None
        for x0 in starts:
            try:
                if self.method == "least_squares":
                    res = least_squares(residual_fn, x0, method="trf",
                                        xtol=self.tolerance, ftol=self.tolerance,
                                        gtol=self.tolerance, max_nfev=self.max_iterations)
                    x, cost, success = res.x, float(res.cost), bool(res.success)
                else:
                    res = minimize(lambda p: float(np.sum(residual_fn(p) ** 2)), x0,
                                   method="Nelder-Mead",
                                   options={"maxiter": self.max_iterations,
                                            "xatol": self.tolerance,
                                            "fatol": self.tolerance})
                    x, cost, success = res.x, float(res.fun), bool(res.success)
            except (RuntimeError, ValueError, FloatingPointError) as exc:
                logger.warning("optimisation from start %s failed: %s", x0, exc)
                continue
            if best is None or cost < best[1]:
                best = (np.asarray(x, dtype=float), cost, success)
        if best is None:
            raise RuntimeError("all optimisation starts failed")
        return best

    def fit_si(self, observed_I, N, I0=None):
        """Fit the effective transmission rate of the SI model to active cases."""
        obs_I = _as_array(observed_I)
        if N <= 0:
            raise ValueError("N must be positive")
        days = len(obs_I) - 1
        I0 = max(float(obs_I[0]) if I0 is None else float(I0), 1.0)
        S0 = float(N) - I0
        scale = max(float(np.max(obs_I)), 1.0)

        def residuals(p):
            pred = predict_si(math.exp(p[0]), N, S0, I0, days)["I"]
            return (pred - obs_I) / scale

        starts = [np.array([math.log(b)]) for b in (0.05, 0.2, 0.5, 1.0)]
        x, _cost, success = self._minimize(_guard(residuals, len(obs_I)), starts)
        beta = math.exp(x[0])
        pred = predict_si(beta, N, S0, I0, days)["I"]
        rmse, mae = _error_metrics(pred, obs_I)
        return EstimationResult("SI", beta, math.nan, math.nan, rmse, mae,
                                self.method, success)

    def fit_sir(self, observed_I, observed_R, N, I0=None, R0=None):
        """Fit beta and gamma of the SIR model to active cases and recovered counts."""
        obs_I = _as_array(observed_I)
        obs_R = _as_array(observed_R)
        if len(obs_I) != len(obs_R):
            raise ValueError("observed_I and observed_R must have the same length")
        if N <= 0:
            raise ValueError("N must be positive")
        days = len(obs_I) - 1
        I0 = max(float(obs_I[0]) if I0 is None else float(I0), 1.0)
        R0 = float(obs_R[0]) if R0 is None else float(R0)
        S0 = float(N) - I0 - R0
        if S0 < 0:
            raise ValueError("initial compartments exceed the population")
        scale_I = max(float(np.max(obs_I)), 1.0)
        scale_R = max(float(np.max(obs_R)), 1.0)

        def predict(p):
            beta, gamma = np.exp(p)
            traj = predict_sir(beta, gamma, N, S0, I0, R0, days)
            return traj["I"], traj["R"]

        def residuals(p):
            pred_I, pred_R = predict(p)
            return np.concatenate([(pred_I - obs_I) / scale_I, (pred_R - obs_R) / scale_R])

        starts = [np.log([b, g]) for b, g in itertools.product((0.1, 0.3, 0.6),
                                                               (0.05, 0.1, 0.3))]
        x, _cost, success = self._minimize(_guard(residuals, 2 * len(obs_I)), starts)
        beta, gamma = np.exp(x)
        pred_I, pred_R = predict(x)
        rmse, mae = _error_metrics(np.concatenate([pred_I, pred_R]),
                                   np.concatenate([obs_I, obs_R]))
        return EstimationResult("SIR", beta, gamma, math.nan, rmse, mae,
                                self.method, success)

    def fit_seir(self, observed_I, observed_R, N, E0=0.0, I0=None, R0=None):
        """Fit beta, sigma and gamma of the SEIR model; E0 is fixed from the data."""
        obs_I = _as_array(observed_I)
        obs_R = _as_array(observed_R)
        if len(obs_I) != len(obs_R):
            raise ValueError("observed_I and observed_R must have the same length")
        if N <= 0:
            raise ValueError("N must be positive")
        days = len(obs_I) - 1
        I0 = max(float(obs_I[0]) if I0 is None else float(I0), 1.0)
        R0 = float(obs_R[0]) if R0 is None else float(R0)
        E0 = float(E0)
        S0 = float(N) - E0 - I0 - R0
        if S0 < 0:
            raise ValueError("initial compartments exceed the population")
        scale_I = max(float(np.max(obs_I)), 1.0)
        scale_R = max(float(np.max(obs_R)), 1.0)

        def predict(p):
            beta, sigma, gamma = np.exp(p)
            traj = predict_seir(beta, sigma, gamma, N, S0, E0, I0, R0, days)
            return traj["I"], traj["R"]

        def residuals(p):
            pred_I, pred_R = predict(p)
            return np.concatenate([(pred_I - obs_I) / scale_I, (pred_R - obs_R) / scale_R])

        starts = [np.log([b, s, g]) for b, s, g in
                  itertools.product((0.2, 0.5, 1.0), (0.1, 0.3), (0.05, 0.2))]
        x, _cost, success = self._minimize(_guard(residuals, 2 * len(obs_I)), starts)
        beta, sigma, gamma = np.exp(x)
        pred_I, pred_R = predict(x)
        rmse, mae = _error_metrics(np.concatenate([pred_I, pred_R]),
                                   np.concatenate([obs_I, obs_R]))
        return EstimationResult("SEIR", beta, gamma, sigma, rmse, mae,
                                self.method, success)


def write_estimation_report(results, path, data_source="", n_days=0):
    """Write fitted parameters and errors to a text file."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    method = results[0].method if results else "n/a"
    lines = [
        "PARAMETER ESTIMATION RESULTS",
        "=" * 78,
        f"Data source: {data_source}",
        f"Observation days: {n_days}",
        f"Optimisation method: {method}",
        "",
        f"{'Model':<8}{'beta':>14}{'gamma':>14}{'sigma':>14}"
        f"{'RMSE':>16}{'MAE':>16}{'converged':>12}",
    ]
    for r in results:
        lines.append(f"{r.model_name:<8}{_fmt(r.fitted_beta):>14}{_fmt(r.fitted_gamma):>14}"
                     f"{_fmt(r.fitted_sigma):>14}{_fmt(r.error):>16}{_fmt(r.mae):>16}"
                     f"{str(r.success):>12}")
    lines.append("")
    for r in results:
        if r.model_name in ("SIR", "SEIR") and math.isfinite(r.fitted_gamma) \
                and r.fitted_gamma > 0:
            lines.append(f"{r.model_name} basic reproduction number beta/gamma = "
                         f"{r.fitted_beta / r.fitted_gamma:.4f}")
    lines.append("")
    lines.append("Notes: RMSE and MAE are computed on the active infectious (I) and "
                 "recovered (R) series; the SI model is fitted to I only.")
    lines.append("For SEIR, beta is the effective transmission rate (beta * contact rate).")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path
