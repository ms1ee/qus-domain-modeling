"""Least-squares parameter estimation for the SIR and SEIR models."""

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Sequence

import numpy as np
from scipy.optimize import least_squares

from models.common import check_number, integrate_ode
from models.seir_model import seir_rhs
from models.sir_model import sir_rhs
from report import write_lines

logger = logging.getLogger(__name__)


@dataclass
class EstimationResult:
    """Fitted value and standard error of one parameter."""

    parameter_name: str
    fitted_value: float
    estimation_error: float


@dataclass
class FitReport:
    """Outcome of one model fit, including model predictions."""

    model_name: str
    results: List[EstimationResult]
    predictions: Dict[str, np.ndarray] = field(default_factory=dict)
    rmse: float = float("nan")
    success: bool = False
    message: str = ""


def _prepare_series(named_series: Dict[str, Sequence[float]]) -> Dict[str, np.ndarray]:
    """Convert observed series to float arrays and validate them."""
    prepared = {}
    lengths = set()
    for name, values in named_series.items():
        array = np.asarray(values, dtype=float)
        if array.ndim != 1 or array.size < 3:
            raise ValueError(f"series '{name}' needs at least 3 one-dimensional points")
        if not np.all(np.isfinite(array)):
            raise ValueError(f"series '{name}' contains non-finite values")
        prepared[name] = array
        lengths.add(array.size)
    if len(lengths) != 1:
        raise ValueError("all observed series must have the same length")
    return prepared


def _scale(values: np.ndarray) -> float:
    """Normalisation factor so that residuals are of order one."""
    return max(float(np.max(np.abs(values))), 1.0)


class ParameterEstimator:
    """Fit SIR and SEIR parameters by bounded nonlinear least squares."""

    def __init__(self, method: str = "trf", tolerance: float = 1e-8,
                 max_iterations: int = 500):
        if method not in ("trf", "dogbox"):
            raise ValueError("method must be 'trf' or 'dogbox'")
        self.method = method
        self.tolerance = check_number("tolerance", tolerance, minimum=0, strict=True)
        self.max_iterations = int(check_number("max_iterations", max_iterations,
                                               minimum=0, strict=True))

    def _optimise(self, residual_fn, x0, lower, upper):
        return least_squares(residual_fn, np.asarray(x0, dtype=float),
                             bounds=(lower, upper), method=self.method,
                             ftol=self.tolerance, xtol=self.tolerance,
                             gtol=self.tolerance, max_nfev=self.max_iterations)

    @staticmethod
    def _standard_errors(jacobian, residuals) -> np.ndarray:
        """Asymptotic standard errors from the Gauss-Newton covariance."""
        n_params = jacobian.shape[1]
        dof = residuals.size - n_params
        if dof <= 0:
            return np.full(n_params, np.nan)
        rss = float(np.sum(residuals ** 2))
        covariance = np.linalg.pinv(jacobian.T @ jacobian) * (rss / dof)
        return np.sqrt(np.clip(np.diag(covariance), 0.0, None))

    def _build_report(self, model_name, names, fit, predictions, observed_pairs) -> FitReport:
        errors = self._standard_errors(fit.jac, fit.fun)
        results = [EstimationResult(name, float(value), float(error))
                   for name, value, error in zip(names, fit.x, errors)]
        squared = [np.asarray(pred - obs, dtype=float) ** 2 for pred, obs in observed_pairs]
        rmse = float(np.sqrt(np.mean(np.concatenate(squared))))
        if not fit.success:
            logger.warning("%s fit did not fully converge: %s", model_name, fit.message)
        return FitReport(model_name=model_name, results=results,
                         predictions=predictions, rmse=rmse,
                         success=bool(fit.success), message=str(fit.message))

    def fit_sir(self, infectious, recovered, population) -> FitReport:
        """Fit beta and gamma of the SIR model to infectious and recovered series."""
        series = _prepare_series({"infectious": infectious, "recovered": recovered})
        obs_i = series["infectious"]
        obs_r = series["recovered"]
        n_pop = check_number("population", population, minimum=0, strict=True)
        i0 = float(obs_i[0])
        r0 = float(obs_r[0])
        s0 = n_pop - i0 - r0
        if s0 < 0:
            raise ValueError("initial observations exceed the population")
        days = obs_i.size - 1
        scale_i = _scale(obs_i)
        scale_r = _scale(obs_r)

        def simulate(params):
            beta, gamma = params
            return integrate_ode(sir_rhs, [s0, i0, r0], days, 1.0,
                                 args=(n_pop, beta, gamma))

        def residuals(params):
            trajectory = simulate(params)
            return np.concatenate([(trajectory[:, 1] - obs_i) / scale_i,
                                   (trajectory[:, 2] - obs_r) / scale_r])

        fit = self._optimise(residuals, [0.2, 0.1], [1e-6, 1e-6], [10.0, 10.0])
        trajectory = simulate(fit.x)
        predictions = {"S": trajectory[:, 0], "I": trajectory[:, 1], "R": trajectory[:, 2]}
        return self._build_report(
            "SIR", ["beta", "gamma"], fit, predictions,
            [(predictions["I"], obs_i), (predictions["R"], obs_r)])

    def fit_seir(self, exposed, infectious, recovered, population) -> FitReport:
        """Fit beta, sigma and gamma of the SEIR model to all three observed series."""
        series = _prepare_series({"exposed": exposed, "infectious": infectious,
                                  "recovered": recovered})
        obs_e = series["exposed"]
        obs_i = series["infectious"]
        obs_r = series["recovered"]
        n_pop = check_number("population", population, minimum=0, strict=True)
        e0 = float(obs_e[0])
        i0 = float(obs_i[0])
        r0 = float(obs_r[0])
        s0 = n_pop - e0 - i0 - r0
        if s0 < 0:
            raise ValueError("initial observations exceed the population")
        days = obs_i.size - 1
        scale_e = _scale(obs_e)
        scale_i = _scale(obs_i)
        scale_r = _scale(obs_r)

        def simulate(params):
            beta, sigma, gamma = params
            return integrate_ode(seir_rhs, [s0, e0, i0, r0], days, 1.0,
                                 args=(n_pop, beta, sigma, gamma, 0.0))

        def residuals(params):
            trajectory = simulate(params)
            return np.concatenate([(trajectory[:, 1] - obs_e) / scale_e,
                                   (trajectory[:, 2] - obs_i) / scale_i,
                                   (trajectory[:, 3] - obs_r) / scale_r])

        fit = self._optimise(residuals, [0.2, 0.1, 0.05],
                             [1e-6, 1e-6, 1e-6], [10.0, 10.0, 10.0])
        trajectory = simulate(fit.x)
        predictions = {"S": trajectory[:, 0], "E": trajectory[:, 1],
                       "I": trajectory[:, 2], "R": trajectory[:, 3]}
        return self._build_report(
            "SEIR", ["beta", "sigma", "gamma"], fit, predictions,
            [(predictions["E"], obs_e), (predictions["I"], obs_i),
             (predictions["R"], obs_r)])


def write_estimation_report(path, fits: Sequence[FitReport]):
    """Write fitted parameters, standard errors and fit quality to a text file."""
    lines = [
        "Parameter estimation results",
        "Generated: " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "Standard errors are asymptotic (Gauss-Newton) approximations.",
        "",
    ]
    for fit in fits:
        lines.append(f"Model: {fit.model_name}")
        lines.append(f"  {'parameter':<12}{'fitted_value':>16}{'std_error':>16}")
        values = {}
        for result in fit.results:
            values[result.parameter_name] = result.fitted_value
            lines.append(f"  {result.parameter_name:<12}{result.fitted_value:>16.6f}"
                         f"{result.estimation_error:>16.6f}")
        if "beta" in values and values.get("gamma", 0) > 0:
            lines.append(f"  {'R0 (beta/gamma)':<12}{values['beta'] / values['gamma']:>16.6f}"
                         f"{'n/a':>16}")
        lines.append(f"  RMSE (counts)     = {fit.rmse:.4f}")
        lines.append(f"  converged         = {fit.success}")
        lines.append(f"  optimiser message = {fit.message}")
        lines.append("")
    return write_lines(path, lines)
