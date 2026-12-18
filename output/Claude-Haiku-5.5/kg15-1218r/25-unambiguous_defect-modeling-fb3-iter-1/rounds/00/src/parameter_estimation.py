"""Parameter estimation for the SI, SIR and SEIR models.

Parameters are fitted with ``scipy.optimize.least_squares`` against the observed
daily infectious and recovered series.  Standard errors are derived from the
Jacobian at the solution.
"""

import logging
import math
import os
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import least_squares

from io_utils import write_text
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from validation import check_positive

logger = logging.getLogger(__name__)


@dataclass
class EstimationResult:
    """Outcome of one parameter fit."""

    model_name: str
    parameter_names: list
    fitted_parameters: dict
    standard_errors: dict
    estimation_error: float
    success: bool
    message: str = ""
    derived: dict = field(default_factory=dict)


def simulate_si(beta, population, i0, n_days):
    """Run an SI model with effective contact rate ``beta`` (r = 1)."""
    model = SIModel({
        "N": population, "beta": beta, "r": 1.0,
        "S0": population - i0, "I0": i0, "days": n_days - 1, "dt": 1.0,
    })
    return model.run_simulation()


def simulate_sir(beta, gamma, population, i0, r0, n_days):
    """Run an SIR model over ``n_days`` daily points."""
    model = SIRModel({
        "N": population, "beta": beta, "gamma": gamma,
        "S0": population - i0 - r0, "I0": i0, "R0": r0,
        "days": n_days - 1, "dt": 1.0,
    })
    return model.run_simulation()


def simulate_seir(beta, sigma, gamma, population, e0, i0, r0, n_days,
                  include_latent=True):
    """Run an SEIR model over ``n_days`` daily points (r = 1, beta is effective)."""
    model = SEIRModel({
        "N": population, "beta": beta, "sigma": sigma, "gamma": gamma, "r": 1.0,
        "S0": population - e0 - i0 - r0, "E0": e0, "I0": i0, "R0": r0,
        "days": n_days - 1, "dt": 1.0,
        "include_latent_infectiousness": include_latent,
    })
    return model.run_simulation()


def _initial_value(series):
    """Initial compartment value from data, at least one individual."""
    return max(float(series[0]), 1.0)


class ParameterEstimator:
    """Least-squares parameter estimation for epidemic models."""

    def __init__(self, method="least_squares", tolerance=1e-8):
        if method != "least_squares":
            raise ValueError(f"unsupported estimation method: {method!r}")
        self.method = method
        self.tolerance = check_positive("tolerance", tolerance)

    @staticmethod
    def _series(values, name):
        """Validate an observed series."""
        array = np.asarray(values, dtype=float)
        if array.ndim != 1 or array.size < 3:
            raise ValueError(f"{name} series needs at least 3 daily points")
        if not np.all(np.isfinite(array)):
            raise ValueError(f"{name} series contains non-finite values")
        return array

    def _fit(self, model_name, names, initial, bounds, simulate, observed, derive=None):
        """Generic weighted least-squares fit with error reporting."""
        series = {key: self._series(values, key) for key, values in observed.items()}
        keys = list(series)
        n_total = sum(series[k].size for k in keys)
        weights = {k: 1.0 / max(1.0, float(np.max(np.abs(series[k])))) for k in keys}
        penalty = np.full(n_total, 1e3)

        def residuals(params):
            try:
                sim = simulate(params)
                res = np.concatenate([
                    (np.asarray(sim[k], dtype=float) - series[k]) * weights[k] for k in keys
                ])
            except (ValueError, FloatingPointError, OverflowError):
                return penalty
            return res if np.all(np.isfinite(res)) else penalty

        try:
            fit = least_squares(
                residuals, np.asarray(initial, dtype=float), bounds=bounds,
                xtol=self.tolerance, ftol=self.tolerance, gtol=self.tolerance,
            )
        except Exception as exc:  # estimation failure must not crash the pipeline
            logger.error("%s estimation failed: %s", model_name, exc)
            nan_params = {name: float("nan") for name in names}
            return EstimationResult(model_name, list(names), nan_params, dict(nan_params),
                                    float("nan"), False, str(exc))

        rmse = float("nan")
        errors = np.full(len(names), np.nan)
        derived = {}
        try:
            sim = simulate(fit.x)
            squared = sum(float(np.sum((np.asarray(sim[k], dtype=float) - series[k]) ** 2))
                          for k in keys)
            rmse = math.sqrt(squared / n_total)
            dof = max(n_total - len(names), 1)
            residual_variance = 2.0 * fit.cost / dof
            jtj = fit.jac.T @ fit.jac
            covariance = residual_variance * np.linalg.pinv(jtj)
            errors = np.sqrt(np.abs(np.diag(covariance)))
            if derive is not None:
                derived = derive(dict(zip(names, fit.x)))
        except (ValueError, np.linalg.LinAlgError) as exc:
            logger.warning("%s: could not compute errors (%s)", model_name, exc)

        fitted = {name: float(value) for name, value in zip(names, fit.x)}
        std_errors = {name: float(value) for name, value in zip(names, errors)}
        logger.info("%s fit: %s, RMSE=%.4f", model_name, fitted, rmse)
        return EstimationResult(model_name, list(names), fitted, std_errors, rmse,
                                bool(fit.success), str(fit.message), derived)

    def estimate_si(self, observed_i, population):
        """Fit the SI transmission rate beta to the infectious series."""
        i_obs = self._series(observed_i, "I")
        i0 = _initial_value(i_obs)
        n_days = i_obs.size
        return self._fit(
            "SI", ["beta"], [0.01], (np.array([1e-8]), np.array([10.0])),
            lambda p: simulate_si(p[0], population, i0, n_days),
            {"I": i_obs},
        )

    def estimate_sir(self, observed_i, observed_r, population):
        """Fit beta and gamma of the SIR model to infectious and recovered series."""
        i_obs = self._series(observed_i, "I")
        r_obs = self._series(observed_r, "R")
        if i_obs.size != r_obs.size:
            raise ValueError("I and R series must have the same length")
        i0 = _initial_value(i_obs)
        r0 = max(float(r_obs[0]), 0.0)
        n_days = i_obs.size
        return self._fit(
            "SIR", ["beta", "gamma"], [0.3, 0.1],
            (np.array([1e-6, 1e-6]), np.array([10.0, 10.0])),
            lambda p: simulate_sir(p[0], p[1], population, i0, r0, n_days),
            {"I": i_obs, "R": r_obs},
            derive=lambda p: {"R0": p["beta"] / p["gamma"]},
        )

    def estimate_seir(self, observed_i, observed_r, observed_e, population):
        """Fit beta (effective), sigma and gamma of the SEIR model."""
        i_obs = self._series(observed_i, "I")
        r_obs = self._series(observed_r, "R")
        e_obs = self._series(observed_e, "E")
        if not (i_obs.size == r_obs.size == e_obs.size):
            raise ValueError("I, R and E series must have the same length")
        i0 = _initial_value(i_obs)
        r0 = max(float(r_obs[0]), 0.0)
        e0 = max(float(e_obs[0]), 0.0)
        n_days = i_obs.size
        return self._fit(
            "SEIR", ["beta", "sigma", "gamma"], [0.3, 0.2, 0.1],
            (np.array([1e-6, 0.01, 1e-6]), np.array([20.0, 5.0, 5.0])),
            lambda p: simulate_seir(p[0], p[1], p[2], population, e0, i0, r0, n_days),
            {"I": i_obs, "R": r_obs},
            derive=lambda p: {"R0": p["beta"] * (1.0 / p["sigma"] + 1.0 / p["gamma"])},
        )


def write_estimation_report(results, path, data_note=""):
    """Write parameter_estimation.txt with fitted values, errors and fit quality."""
    lines = ["Parameter estimation results", "=" * 40]
    if data_note:
        lines.append(f"Data: {data_note}")
    for result in results:
        lines.append("")
        lines.append(f"[{result.model_name}]")
        lines.append(f"Converged: {result.success}")
        lines.append(f"Message: {result.message}")
        for name in result.parameter_names:
            value = result.fitted_parameters[name]
            error = result.standard_errors[name]
            lines.append(f"{name} = {value:.6g} +/- {error:.3g}")
        for key, value in result.derived.items():
            lines.append(f"{key} (derived) = {value:.4f}")
        lines.append(f"estimation_error (RMSE of fitted series) = {result.estimation_error:.6g}")
    write_text(path, lines)
    logger.info("Parameter estimation report written to %s", path)
    return os.path.abspath(path)
