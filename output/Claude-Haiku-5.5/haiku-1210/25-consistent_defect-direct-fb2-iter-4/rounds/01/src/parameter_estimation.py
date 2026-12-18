"""Parameter estimation for the SI, SIR and SEIR models by nonlinear least squares.

Each model is integrated from the first observed day and fitted to the observed daily
active infections (I) and removed population (R). Residuals are scaled by the maximum of
each series. Two optimisers (trust-region reflective and dogbox) are run from several
starting points, and the best solution is kept.
"""

import logging
import math
import os
import warnings

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares

from config import write_lines

logger = logging.getLogger(__name__)


def _si_rhs(y, t, N, k):
    S, I = y
    new_infections = k * S * I / N
    return [-new_infections, new_infections]


def _sir_rhs(y, t, N, beta, gamma):
    S, I, R = y
    new_infections = beta * S * I / N
    return [-new_infections, new_infections - gamma * I, gamma * I]


def _seir_rhs(y, t, N, beta, sigma, gamma):
    S, E, I, R = y
    new_infections = beta * S * I / N
    return [-new_infections, new_infections - sigma * E, sigma * E - gamma * I, gamma * I]


MODEL_SPECS = {
    "SI": {
        "rhs": _si_rhs,
        "names": ["k"],
        "lower": [1e-6],
        "upper": [5.0],
        "starts": [[0.05], [0.2], [0.5]],
        "outputs": {"I": 1},
    },
    "SIR": {
        "rhs": _sir_rhs,
        "names": ["beta", "gamma"],
        "lower": [1e-6, 1e-6],
        "upper": [5.0, 5.0],
        "starts": [[0.2, 0.05], [0.5, 0.1], [0.1, 0.3]],
        "outputs": {"I": 1, "R": 2},
    },
    "SEIR": {
        "rhs": _seir_rhs,
        "names": ["beta", "sigma", "gamma"],
        "lower": [1e-6, 1e-6, 1e-6],
        "upper": [5.0, 5.0, 5.0],
        "starts": [[0.3, 0.2, 0.1], [0.5, 0.1, 0.05], [0.2, 0.3, 0.2]],
        "outputs": {"I": 2, "R": 3},
    },
}


class ParameterEstimator:
    """Fits SI, SIR and SEIR models to processed epidemic series."""

    def __init__(self, processed, population):
        missing = [c for c in ("S", "E", "I", "R") if c not in processed.columns]
        if missing:
            raise ValueError("processed data lacks columns: %s" % missing)
        if population is None or population <= 0:
            raise ValueError("population must be positive")
        self.N = float(population)
        self.E_obs = processed["E"].to_numpy(float)
        self.I_obs = processed["I"].to_numpy(float)
        self.R_obs = processed["R"].to_numpy(float)
        self.n = len(self.I_obs)
        if self.n < 5:
            raise ValueError("at least 5 daily observations are required for estimation")
        self.t = np.arange(self.n, dtype=float)
        self.I_scale = max(float(np.max(np.abs(self.I_obs))), 1.0)
        self.R_scale = max(float(np.max(np.abs(self.R_obs))), 1.0)

    def _initial_state(self, name):
        I0 = float(self.I_obs[0])
        R0 = float(self.R_obs[0])
        E0 = float(self.E_obs[0])
        if name == "SI":
            return np.array([self.N - I0, I0])
        if name == "SIR":
            return np.array([self.N - I0 - R0, I0, R0])
        return np.array([self.N - E0 - I0 - R0, E0, I0, R0])

    def _solve(self, name, params):
        spec = MODEL_SPECS[name]
        args = (self.N,) + tuple(float(p) for p in params)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            solution = odeint(spec["rhs"], self._initial_state(name), self.t, args=args)
        solution = np.nan_to_num(solution, nan=0.0, posinf=self.N, neginf=0.0)
        return np.clip(solution, 0.0, None)

    def fit_model(self, name):
        """Estimate the parameters of model ``name`` ('SI', 'SIR' or 'SEIR')."""
        if name not in MODEL_SPECS:
            raise ValueError("unknown model %r" % name)
        spec = MODEL_SPECS[name]
        observed = {"I": (self.I_obs, self.I_scale), "R": (self.R_obs, self.R_scale)}

        def residuals(params):
            sol = self._solve(name, params)
            parts = []
            for key, col in spec["outputs"].items():
                obs, scale = observed[key]
                parts.append((sol[:, col] - obs) / scale)
            return np.concatenate(parts)

        best = None
        for method in ("trf", "dogbox"):
            for start in spec["starts"]:
                try:
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore")
                        result = least_squares(
                            residuals, np.asarray(start, dtype=float),
                            bounds=(spec["lower"], spec["upper"]),
                            method=method, max_nfev=500)
                except (ValueError, np.linalg.LinAlgError) as exc:
                    logger.warning("%s fit (%s, start %s) failed: %s",
                                   name, method, start, exc)
                    continue
                if not np.all(np.isfinite(result.fun)):
                    continue
                if best is None or result.cost < best.cost:
                    best = result
        if best is None:
            raise RuntimeError("parameter estimation failed for model %s" % name)
        return self._summarize(name, best)

    def _summarize(self, name, result):
        spec = MODEL_SPECS[name]
        params = np.asarray(result.x, dtype=float)
        m = result.fun.size
        k = params.size
        dof = max(m - k, 1)
        s2 = 2.0 * result.cost / dof
        try:
            cov = np.linalg.pinv(result.jac.T @ result.jac) * s2
            std = np.sqrt(np.clip(np.diag(cov), 0.0, None))
        except (ValueError, np.linalg.LinAlgError):
            std = np.full(k, np.nan)
        with np.errstate(divide="ignore", invalid="ignore"):
            rel = np.where(params != 0, std / np.abs(params), np.nan)

        sol = self._solve(name, params)
        fitted = {key: sol[:, col] for key, col in spec["outputs"].items()}
        observed = {"I": self.I_obs, "R": self.R_obs}
        rmse, mae = {}, {}
        for key in fitted:
            err = fitted[key] - observed[key]
            rmse[key] = float(np.sqrt(np.mean(err ** 2)))
            mae[key] = float(np.mean(np.abs(err)))

        r0 = None
        if name in ("SIR", "SEIR"):
            beta = params[spec["names"].index("beta")]
            gamma = params[spec["names"].index("gamma")]
            r0 = float(beta / gamma) if gamma > 0 else math.inf

        return {
            "model": name,
            "parameter_names": list(spec["names"]),
            "parameter_values": [float(p) for p in params],
            "standard_errors": [float(s) for s in std],
            "relative_errors": [float(r) for r in rel],
            "R0": r0,
            "fitted": fitted,
            "rmse": rmse,
            "mae": mae,
            "cost": float(result.cost),
            "success": bool(result.success),
        }

    def predict(self, name, params):
        """Integrate model ``name`` with ``params`` from the first observed day."""
        sol = self._solve(name, params)
        return {key: sol[:, col] for key, col in MODEL_SPECS[name]["outputs"].items()}

    def fit_all(self):
        """Fit every model in MODEL_SPECS. Returns {name: fit_result}."""
        return {name: self.fit_model(name) for name in MODEL_SPECS}


def write_parameter_estimation(fits, path, n_obs):
    """Write fitted parameters, standard errors, relative errors and fit errors to a text file."""
    lines = [
        "Parameter estimation results",
        "Observed series: daily active infections (I) and removed population (R), "
        "n = %d days" % n_obs,
        "Method: nonlinear least squares (TRF and dogbox, multi-start); residuals scaled "
        "by the series maximum.",
        "",
    ]
    for name in ("SI", "SIR", "SEIR"):
        fit = fits.get(name)
        if fit is None:
            lines.append("Model %s: not available" % name)
            lines.append("")
            continue
        lines.append("Model: %s" % name)
        for pname, value, se, rel in zip(fit["parameter_names"], fit["parameter_values"],
                                         fit["standard_errors"], fit["relative_errors"]):
            lines.append("  %s = %.6g   std_error = %.4g   relative_error = %.2f%%"
                         % (pname, value, se, 100.0 * rel))
        if fit["R0"] is not None:
            label = "beta/gamma" if name == "SIR" else "effective beta/gamma"
            lines.append("  R0 (%s) = %.4f" % (label, fit["R0"]))
        for key in fit["rmse"]:
            lines.append("  fit RMSE(%s) = %.4f   fit MAE(%s) = %.4f"
                         % (key, fit["rmse"][key], key, fit["mae"][key]))
        lines.append("  cost = %.6g   converged = %s" % (fit["cost"], fit["success"]))
        lines.append("")
    write_lines(path, lines)
    return path
