"""Parameter estimation for SI, SIR and SEIR models fitted to processed COVID-19 data."""

import logging
import os
from dataclasses import dataclass

import numpy as np
from scipy.optimize import least_squares, minimize

from config import write_text
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

SUPPORTED_METHODS = ("least_squares", "nelder_mead")
SI_CONTACT_RATE = 10.0      # fixed contact rate used when fitting SI
SEIR_CONTACT_RATE = 20.0    # fixed contact rate used when fitting SEIR
PENALTY = 1e3               # residual value for infeasible parameter sets


@dataclass
class EstimationResult:
    """A fitted parameter with its standard error."""

    parameter_name: str
    fitted_value: float
    error: float


@dataclass
class FitOutcome:
    """Result of fitting one model to the data."""

    model_name: str
    estimates: list
    predictions: dict
    rmse: float
    sum_squared_residuals: float


def _numerical_jacobian(residual, x):
    """Forward-difference Jacobian of the residual vector at x."""
    base = residual(x)
    jacobian = np.empty((base.size, x.size))
    for j in range(x.size):
        step = 1e-6 * max(abs(x[j]), 1e-4)
        shifted = x.copy()
        shifted[j] += step
        jacobian[:, j] = (residual(shifted) - base) / step
    return jacobian


class ParameterEstimator:
    """Fits SI, SIR and SEIR models to observed active cases and removed counts."""

    def __init__(self, method="least_squares", max_iterations=200, tolerance=1e-8):
        if method not in SUPPORTED_METHODS:
            raise ValueError(f"method must be one of {SUPPORTED_METHODS}, got {method!r}")
        if int(max_iterations) < 1:
            raise ValueError("max_iterations must be at least 1")
        if float(tolerance) <= 0:
            raise ValueError("tolerance must be positive")
        self.method = method
        self.max_iterations = int(max_iterations)
        self.tolerance = float(tolerance)

    def _optimise(self, residual, x0, lower, upper):
        """Minimise the residuals with the configured algorithm."""
        if self.method == "least_squares":
            result = least_squares(residual, x0, bounds=(lower, upper),
                                   max_nfev=self.max_iterations, xtol=self.tolerance,
                                   ftol=self.tolerance, gtol=self.tolerance)
            return result.x
        result = minimize(lambda p: float(np.sum(residual(p) ** 2)), x0,
                          method="Nelder-Mead", bounds=list(zip(lower, upper)),
                          options={"maxiter": self.max_iterations,
                                   "xatol": self.tolerance, "fatol": self.tolerance})
        return result.x

    @staticmethod
    def _standard_errors(residual, x):
        """Approximate standard errors from the Gauss-Newton covariance estimate."""
        residuals = residual(x)
        jacobian = _numerical_jacobian(residual, x)
        dof = max(residuals.size - x.size, 1)
        scale = float(residuals @ residuals) / dof
        normal = jacobian.T @ jacobian
        try:
            covariance = np.linalg.inv(normal) * scale
        except np.linalg.LinAlgError:
            covariance = np.linalg.pinv(normal) * scale
        return np.sqrt(np.abs(np.diag(covariance)))

    def _fit(self, model_name, names, x0, lower, upper, simulate, observed):
        """Generic bounded fit of simulate(params) to the observed arrays."""
        x0 = np.asarray(x0, dtype=float)
        lower = np.asarray(lower, dtype=float)
        upper = np.asarray(upper, dtype=float)
        scales = {key: max(float(np.max(np.abs(values))), 1.0)
                  for key, values in observed.items()}
        n_residuals = sum(values.size for values in observed.values())

        def residual(params):
            try:
                simulated = simulate(np.asarray(params, dtype=float))
            except ValueError:
                return np.full(n_residuals, PENALTY)
            return np.concatenate([(simulated[key] - observed[key]) / scales[key]
                                   for key in observed])

        x = self._optimise(residual, x0, lower, upper)
        x = np.clip(x, lower, upper)
        residuals = residual(x)
        errors = self._standard_errors(residual, x)
        simulated = simulate(x)
        rmse = float(np.sqrt(np.mean((simulated["I"] - observed["I"]) ** 2)))
        estimates = [EstimationResult(name, float(value), float(error))
                     for name, value, error in zip(names, x, errors)]
        logger.info("%s fitted: %s", model_name,
                    ", ".join(f"{e.parameter_name}={e.fitted_value:.6g}" for e in estimates))
        return FitOutcome(model_name, estimates,
                          {key: simulated[key] for key in observed},
                          rmse, float(np.sum(residuals ** 2)))

    def fit_si(self, observed_I, population, initial_I, days):
        """Fit the SI transmission rate beta (contact rate fixed) to active cases."""
        observed = {"I": np.asarray(observed_I, dtype=float)}

        def simulate(p):
            return SIModel({"N": population, "beta": float(p[0]), "r": SI_CONTACT_RATE,
                            "S0": population - initial_I, "I0": initial_I,
                            "days": days, "dt": 1.0}).run_simulation()

        return self._fit("SI", ["beta"], [0.05], [1e-6], [1.0], simulate, observed)

    def fit_sir(self, observed_I, observed_R, population, initial_I, initial_R, days):
        """Fit beta and gamma of the SIR model to active cases and removed counts."""
        observed = {"I": np.asarray(observed_I, dtype=float),
                    "R": np.asarray(observed_R, dtype=float)}

        def simulate(p):
            return SIRModel({"N": population, "beta": float(p[0]), "gamma": float(p[1]),
                             "S0": population - initial_I - initial_R, "I0": initial_I,
                             "R0": initial_R, "days": days, "dt": 1.0}).run_simulation()

        return self._fit("SIR", ["beta", "gamma"], [0.2, 0.1], [1e-6, 1e-6], [5.0, 5.0],
                         simulate, observed)

    def fit_seir(self, observed_I, observed_R, population, initial_E, initial_I,
                 initial_R, days):
        """Fit beta, sigma and gamma of the SEIR model (contact rate fixed)."""
        observed = {"I": np.asarray(observed_I, dtype=float),
                    "R": np.asarray(observed_R, dtype=float)}

        def simulate(p):
            return SEIRModel({"N": population, "beta": float(p[0]), "sigma": float(p[1]),
                              "gamma": float(p[2]), "r": SEIR_CONTACT_RATE,
                              "S0": population - initial_E - initial_I - initial_R,
                              "E0": initial_E, "I0": initial_I, "R0": initial_R,
                              "days": days, "dt": 1.0}).run_simulation()

        return self._fit("SEIR", ["beta", "sigma", "gamma"], [0.03, 0.1, 0.1],
                         [1e-6, 1e-3, 1e-3], [1.0, 2.0, 2.0], simulate, observed)

    def fit_all(self, observed_I, observed_R, observed_E, population):
        """Fit SI, SIR and SEIR to the processed series.

        Returns:
            dict mapping "SI", "SIR", "SEIR" to FitOutcome objects.
        """
        I = np.asarray(observed_I, dtype=float)
        R = np.asarray(observed_R, dtype=float)
        E = np.asarray(observed_E, dtype=float)
        if not (I.size == R.size == E.size) or I.size < 3:
            raise ValueError("observed series must have equal lengths of at least 3")
        days = I.size - 1
        population = float(population)
        initial_I = max(float(I[0]), 1.0)
        initial_R = max(float(R[0]), 0.0)
        initial_E = max(float(E[0]), 0.0)
        return {
            "SI": self.fit_si(I, population, initial_I, days),
            "SIR": self.fit_sir(I, R, population, initial_I, initial_R, days),
            "SEIR": self.fit_seir(I, R, population, initial_E, initial_I, initial_R, days),
        }


def write_estimation_report(path, outcomes, method):
    """Write fitted parameters, errors and fit statistics to a text file."""
    lines = ["Parameter estimation results", f"Method: {method}",
             "Values are fitted parameters with standard errors (+/-).", ""]
    for name, outcome in outcomes.items():
        lines.append(f"[{name}]")
        values = {}
        for estimate in outcome.estimates:
            values[estimate.parameter_name] = estimate.fitted_value
            lines.append(f"  {estimate.parameter_name} = {estimate.fitted_value:.6g} "
                         f"+/- {estimate.error:.3g}")
        if name == "SIR" and values.get("gamma"):
            lines.append(f"  R0 (beta/gamma) = {values['beta'] / values['gamma']:.4g}")
        if name == "SEIR" and values.get("gamma"):
            lines.append("  R0 (beta*r/gamma) = "
                         f"{values['beta'] * SEIR_CONTACT_RATE / values['gamma']:.4g}")
        lines.append(f"  RMSE (active cases) = {outcome.rmse:.4f}")
        lines.append(f"  Sum of squared normalised residuals = "
                     f"{outcome.sum_squared_residuals:.6g}")
        lines.append("")
    return write_text(path, lines)


def estimation_output_path(results_dir):
    """Return the canonical location of the parameter estimation report."""
    return os.path.join(results_dir, "parameter_estimation.txt")
