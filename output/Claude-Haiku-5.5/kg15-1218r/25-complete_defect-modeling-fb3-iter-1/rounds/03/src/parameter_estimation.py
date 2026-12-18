"""Parameter estimation for the SIR and SEIR models using Hubei data.

The fits minimise the normalised residuals between simulated and observed
active infections (I) and cumulative removals (R) with scipy's trust-region
least-squares solver. Standard errors come from the Gauss-Newton approximation
of the covariance matrix.
"""

import math

import numpy as np
from scipy.optimize import least_squares

from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from reporting import write_lines
from validation import require_positive_int, require_time_step


def _as_series(observed, key):
    """Return observed[key] as a 1-D float array with finite values."""
    if key not in observed:
        raise ValueError(f"observed data must contain the key '{key}'")
    arr = np.asarray(observed[key], dtype=float).ravel()
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"observed series '{key}' contains non-finite values")
    return arr


class ParameterEstimator:
    """Fit SIR and SEIR parameters to observed I and R series (one value per day)."""

    def __init__(self, observed, population, dt=0.5):
        self.population = require_positive_int("population", population)
        self.dt = require_time_step("dt", dt)
        self.I = _as_series(observed, "I")
        self.R = _as_series(observed, "R")
        if self.I.size != self.R.size:
            raise ValueError("observed I and R series must have the same length")
        if self.I.size < 3:
            raise ValueError("at least three observed days are required")
        self.days = self.I.size - 1
        self.I0 = float(self.I[0])
        self.R0 = float(self.R[0])
        self.E0 = 0.0
        self.S0 = self.population - self.I0 - self.R0
        if self.S0 < 0:
            raise ValueError("initial infectious and removed counts exceed the population")
        self.scale_I = max(float(np.max(np.abs(self.I))), 1.0)
        self.scale_R = max(float(np.max(np.abs(self.R))), 1.0)

    # ------------------------------------------------------------------ simulators
    def simulate_sir(self, beta, gamma):
        """Run the SIR model with the given parameters on the observed time grid."""
        config = {
            "N": self.population, "beta": beta, "gamma": gamma,
            "S0": self.S0, "I0": self.I0, "R0": self.R0,
            "days": self.days, "dt": self.dt,
        }
        return SIRModel(config).run_simulation()

    def simulate_seir(self, beta_effective, sigma, gamma):
        """Run the SEIR model (contact rate fixed to 1) on the observed time grid."""
        config = {
            "N": self.population, "beta": beta_effective, "sigma": sigma,
            "gamma": gamma, "r": 1.0, "exposed_infectiousness": 0.0,
            "S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0,
            "days": self.days, "dt": self.dt,
        }
        return SEIRModel(config).run_simulation()

    def predict(self, model_name, fit):
        """Return the model trajectory (keys I and R) for a completed fit."""
        values = {key: item["value"] for key, item in fit["parameters"].items()}
        if model_name == "SIR":
            return self.simulate_sir(values["beta"], values["gamma"])
        if model_name == "SEIR":
            return self.simulate_seir(values["beta_effective"], values["sigma"],
                                      values["gamma"])
        raise ValueError(f"unknown model name: {model_name}")

    # -------------------------------------------------------------------- fitting
    def _residual_function(self, simulate):
        """Build the residual function used by least_squares."""
        size = 2 * self.I.size

        def residual(params):
            try:
                out = simulate(params)
            except ValueError:
                # Infeasible parameter values receive a large, finite penalty.
                return np.full(size, 1e3)
            return np.concatenate((
                (out["I"] - self.I) / self.scale_I,
                (out["R"] - self.R) / self.scale_R,
            ))

        return residual

    def _summarize(self, model_name, result, names, derived):
        """Convert a least_squares result into a fit summary dictionary."""
        residual = np.asarray(result.fun, dtype=float)
        jac = np.asarray(result.jac, dtype=float)
        dof = max(residual.size - len(names), 1)
        sigma2 = float(np.sum(residual ** 2)) / dof
        try:
            covariance = np.linalg.pinv(jac.T @ jac) * sigma2
            errors = np.sqrt(np.abs(np.diag(covariance)))
        except np.linalg.LinAlgError:
            errors = np.full(len(names), math.nan)

        parameters = {}
        for name, value, error in zip(names, result.x, errors):
            value = float(value)
            error = float(error)
            relative = abs(error / value) * 100.0 if value != 0 else math.nan
            parameters[name] = {"value": value, "error": error,
                                "relative_error_percent": relative}
        return {
            "model": model_name,
            "parameters": parameters,
            "derived": derived,
            "success": bool(result.success),
            "message": str(result.message),
            "cost": float(result.cost),
            "normalized_rmse": float(np.sqrt(np.mean(residual ** 2))),
        }

    def fit_sir(self, initial=(0.3, 0.1)):
        """Estimate beta and gamma of the SIR model."""
        residual = self._residual_function(lambda p: self.simulate_sir(p[0], p[1]))
        result = least_squares(
            residual,
            x0=np.asarray(initial, dtype=float),
            bounds=([1e-6, 1e-6], [5.0, 5.0]),
            x_scale="jac",
        )
        beta, gamma = result.x
        derived = {"R0_basic (beta/gamma)": float(beta / gamma)}
        return self._summarize("SIR", result, ["beta", "gamma"], derived)

    def fit_seir(self, initial=(0.3, 0.1, 0.1)):
        """Estimate the effective transmission rate, sigma and gamma of the SEIR model."""
        residual = self._residual_function(
            lambda p: self.simulate_seir(p[0], p[1], p[2])
        )
        result = least_squares(
            residual,
            x0=np.asarray(initial, dtype=float),
            bounds=([1e-6, 1e-6, 1e-6], [5.0, 5.0, 5.0]),
            x_scale="jac",
        )
        beta, sigma, gamma = result.x
        derived = {"R0_basic (beta/gamma)": float(beta / gamma)}
        return self._summarize("SEIR", result,
                               ["beta_effective", "sigma", "gamma"], derived)


def write_estimation_file(path, fits, info):
    """Write fitted values, standard errors and fit statistics to a text file."""
    lines = [
        "Parameter estimation results (Hubei Province COVID-19 data)",
        "",
        f"Source file: {info.get('source')}",
        f"Rows x columns: {info.get('rows')} x {info.get('columns')}",
        f"Observed days: {info.get('days')}",
        f"Population used: {info.get('population')}",
        "",
    ]
    for model_name, fit in fits.items():
        lines.append(f"[{model_name}] fitted parameters (value +/- standard error)")
        for name, item in fit["parameters"].items():
            lines.append(
                f"  {name}: {item['value']:.6g} +/- {item['error']:.3g} "
                f"(relative error {item['relative_error_percent']:.2f}%)"
            )
        for name, value in fit["derived"].items():
            lines.append(f"  {name}: {value:.4f}")
        lines.append(f"  normalized RMSE: {fit['normalized_rmse']:.5f}")
        lines.append(f"  optimizer converged: {fit['success']} ({fit['message']})")
        lines.append("")
    return write_lines(path, lines)
