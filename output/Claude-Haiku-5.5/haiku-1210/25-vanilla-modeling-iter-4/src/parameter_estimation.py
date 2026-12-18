"""Parameter estimation for the SIR and SEIR models fitted to observed epidemic data."""

import logging
from dataclasses import dataclass

import numpy as np
from scipy.optimize import least_squares, minimize

from config import write_text_lines
from models.seir_model import SEIRModel
from models.sir_model import SIRModel

LOGGER = logging.getLogger(__name__)
PENALTY = 1e3
PARAM_LOWER = 1e-6
PARAM_UPPER = 10.0


@dataclass
class EstimationResult:
    """Fitted value and standard error of one model parameter."""

    parameter_name: str
    fitted_value: float
    error: float


def _observation_scale(observed, keys):
    """Scale used to normalise residuals (keeps the optimisation well conditioned)."""
    peak = max(float(np.max(np.abs(observed[k]))) for k in keys)
    return max(1.0, peak)


def _residual_vector(simulate, params, observed, keys, scale, length):
    """Normalised residuals between simulated and observed series.

    If the model cannot be evaluated for these parameters a large penalty vector
    is returned so the optimiser moves away from the infeasible region.
    """
    try:
        predicted = simulate(params)
    except (ValueError, FloatingPointError, OverflowError):
        return np.full(len(keys) * length, PENALTY)
    parts = [(predicted[k] - observed[k]) / scale for k in keys]
    return np.concatenate(parts)


def _standard_errors(jacobian, residuals):
    """Approximate standard errors from the Gauss-Newton covariance estimate."""
    dof = max(1, residuals.size - jacobian.shape[1])
    s2 = float(np.sum(residuals ** 2)) / dof
    try:
        cov = np.linalg.pinv(jacobian.T @ jacobian) * s2
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        return np.full(jacobian.shape[1], np.nan)


class ParameterEstimator:
    """Fits SIR and SEIR parameters to daily compartment data."""

    SUPPORTED_METHODS = ("least_squares", "nelder-mead")

    def __init__(self, method="least_squares", tolerance=1e-8):
        if method not in self.SUPPORTED_METHODS:
            raise ValueError(f"unsupported estimation method {method!r}; choose from {self.SUPPORTED_METHODS}")
        if not tolerance > 0:
            raise ValueError(f"tolerance must be positive, got {tolerance}")
        self.method = method
        self.tolerance = float(tolerance)

    @staticmethod
    def _extract(daily, columns):
        """Return the requested columns as float arrays after validating them."""
        missing = [c for c in columns if c not in daily.columns]
        if missing:
            raise ValueError(f"daily data is missing columns: {missing}")
        if len(daily) < 3:
            raise ValueError("at least three daily observations are required for fitting")
        observed = {c: daily[c].to_numpy(dtype=float) for c in columns}
        for name, values in observed.items():
            if not np.all(np.isfinite(values)):
                raise ValueError(f"column {name} contains non-finite values")
        return observed

    def _minimize(self, residual_fn, x0, lower, upper):
        """Minimise the residuals; returns (parameters, standard errors)."""
        lower = np.asarray(lower, dtype=float)
        upper = np.asarray(upper, dtype=float)
        x0 = np.asarray(x0, dtype=float)
        if self.method == "least_squares":
            res = least_squares(
                residual_fn,
                x0,
                bounds=(lower, upper),
                x_scale="jac",
                xtol=self.tolerance,
                ftol=self.tolerance,
                gtol=self.tolerance,
                max_nfev=2000,
            )
            errors = _standard_errors(res.jac, res.fun)
            return res.x, errors

        def loss(p):
            return float(np.sum(residual_fn(p) ** 2))

        res = minimize(
            loss,
            x0,
            method="Nelder-Mead",
            bounds=list(zip(lower, upper)),
            options={"xatol": self.tolerance, "fatol": self.tolerance, "maxiter": 5000},
        )
        return np.clip(res.x, lower, upper), np.full(len(x0), np.nan)

    @staticmethod
    def _build_outcome(model_name, names, values, errors, predicted, observed, keys, r0_value=None):
        """Assemble the result dictionary for one fitted model."""
        params = [
            EstimationResult(str(n), float(v), float(e)) for n, v, e in zip(names, values, errors)
        ]
        rmse = {k: float(np.sqrt(np.mean((predicted[k] - observed[k]) ** 2))) for k in keys}
        return {
            "model": model_name,
            "parameters": params,
            "parameter_values": {n: float(v) for n, v in zip(names, values)},
            "rmse": rmse,
            "predicted": predicted,
            "basic_reproduction_number": r0_value,
        }

    def fit_sir(self, daily, population):
        """Fit beta and gamma of the SIR model to the observed I and R series."""
        observed = self._extract(daily, ("I", "R"))
        n_pop = float(population)
        days = len(daily) - 1
        i0, r0 = float(observed["I"][0]), float(observed["R"][0])
        s0 = n_pop - i0 - r0
        keys = ("I", "R")
        scale = _observation_scale(observed, keys)

        def simulate(p):
            cfg = {"N": n_pop, "beta": p[0], "gamma": p[1], "S0": s0, "I0": i0, "R0": r0,
                   "days": days, "dt": 1.0}
            return SIRModel(cfg).run_simulation()

        def residuals(p):
            return _residual_vector(simulate, p, observed, keys, scale, days + 1)

        values, errors = self._minimize(residuals, [0.3, 0.1], [PARAM_LOWER] * 2, [PARAM_UPPER] * 2)
        predicted = simulate(values)
        outcome = self._build_outcome(
            "SIR", ["beta", "gamma"], values, errors, predicted, observed, keys,
            r0_value=float(values[0] / values[1]),
        )
        LOGGER.info("SIR fit: beta=%.4f gamma=%.4f", values[0], values[1])
        return outcome

    def fit_seir(self, daily, population):
        """Fit beta, sigma and gamma of the SEIR model (contact rate fixed to 1).

        The effective transmission rate is therefore identified as ``beta``.
        """
        observed = self._extract(daily, ("E", "I", "R"))
        n_pop = float(population)
        days = len(daily) - 1
        e0 = float(observed["E"][0])
        i0 = float(observed["I"][0])
        r0 = float(observed["R"][0])
        s0 = n_pop - e0 - i0 - r0
        keys = ("I", "R")
        scale = _observation_scale(observed, keys)

        def simulate(p):
            cfg = {"N": n_pop, "beta": p[0], "sigma": p[1], "gamma": p[2], "r": 1.0,
                   "S0": s0, "E0": e0, "I0": i0, "R0": r0, "days": days, "dt": 1.0,
                   "latent_infectiousness": 0.0}
            return SEIRModel(cfg).run_simulation()

        def residuals(p):
            return _residual_vector(simulate, p, observed, keys, scale, days + 1)

        values, errors = self._minimize(
            residuals, [0.3, 0.1, 0.1], [PARAM_LOWER] * 3, [PARAM_UPPER] * 3
        )
        predicted = simulate(values)
        outcome = self._build_outcome(
            "SEIR", ["beta", "sigma", "gamma"], values, errors, predicted, observed, keys,
            r0_value=float(values[0] / values[2]),
        )
        LOGGER.info("SEIR fit: beta=%.4f sigma=%.4f gamma=%.4f", values[0], values[1], values[2])
        return outcome

    def estimate_all(self, daily, population):
        """Fit both SIR and SEIR; returns a list of outcome dictionaries."""
        return [self.fit_sir(daily, population), self.fit_seir(daily, population)]


def write_estimation_report(outcomes, path, method, source_description=""):
    """Write output/results/parameter_estimation.txt with values, errors and fit quality."""
    lines = [
        "Parameter estimation results",
        f"Method: {method}",
        f"Data source: {source_description or 'Hubei epidemic data (derived daily S, E, I, R)'}",
        "Errors are standard errors from the Gauss-Newton covariance estimate.",
        "",
    ]
    for outcome in outcomes:
        lines.append(f"Model: {outcome['model']}")
        for param in outcome["parameters"]:
            lines.append(
                f"  {param.parameter_name} = {param.fitted_value:.6f} (error: {param.error:.6f})"
            )
        r0 = outcome.get("basic_reproduction_number")
        if r0 is not None:
            lines.append(f"  basic reproduction number = {r0:.4f}")
        for key, value in outcome["rmse"].items():
            lines.append(f"  RMSE ({key}) = {value:.4f}")
        lines.append("")
    return write_text_lines(path, lines)
