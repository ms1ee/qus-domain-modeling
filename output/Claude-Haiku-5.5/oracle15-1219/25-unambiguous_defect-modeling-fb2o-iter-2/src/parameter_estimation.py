"""Parameter estimation for the SI, SIR and SEIR models.

Models are fitted to the observed cumulative confirmed cases (cumulative infections).
Standard errors come from the numerical Jacobian of the fit residuals.
"""

import logging
import math
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import least_squares, minimize

from config import write_text_lines
from models.numerics import check_int, check_number
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

# (parameter name, initial guess, lower bound, upper bound)
PARAMETER_SPECS = {
    "SI": [("beta_r", 0.1, 1e-6, 5.0)],
    "SIR": [("beta", 0.2, 1e-4, 5.0), ("gamma", 0.05, 1e-4, 2.0)],
    "SEIR": [("beta", 0.2, 1e-4, 5.0), ("sigma", 0.2, 1e-3, 2.0), ("gamma", 0.05, 1e-4, 2.0)],
}
SUPPORTED_METHODS = ("least_squares", "nelder-mead")
PENALTY = 1e3


@dataclass
class ParameterEstimate:
    """A fitted parameter with its standard error."""
    parameter_name: str
    fitted_value: float
    error: float


@dataclass
class PredictionEvaluation:
    """Mean squared error and mean absolute error of a prediction."""
    mse: float
    mae: float


@dataclass
class FitResult:
    """Outcome of fitting one model."""
    model_name: str
    estimates: list
    predicted: np.ndarray
    train_length: int
    train_errors: PredictionEvaluation
    test_errors: PredictionEvaluation
    success: bool
    message: str
    n_evaluations: int
    parameters: dict = field(default_factory=dict)


def prediction_errors(y_true, y_pred):
    """Return MSE and MAE between observed and predicted arrays (NaN when empty)."""
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    if y_true.size == 0 or y_true.size != y_pred.size:
        return PredictionEvaluation(float("nan"), float("nan"))
    diff = y_pred - y_true
    return PredictionEvaluation(float(np.mean(diff ** 2)), float(np.mean(np.abs(diff))))


def run_model(model_name, params, population, cumulative0, recovered0, days, dt):
    """Simulate a model and return predicted cumulative infections (N - S) for days 0..days.

    ``params`` follow PARAMETER_SPECS. For SEIR/SIR the fitted ``beta`` is the effective
    transmission rate (beta * contact rate, with contact rate 1).
    """
    if model_name == "SI":
        i0 = max(float(cumulative0), 1.0)
        model = SIModel({"N": population, "beta": params[0], "r": 1.0,
                         "S0": population - i0, "I0": i0, "days": days, "dt": dt})
        return population - model.run_simulation()["S"]

    i0 = max(float(cumulative0) - float(recovered0), 1.0)
    r0 = float(recovered0)
    s0 = population - i0 - r0
    if model_name == "SIR":
        model = SIRModel({"N": population, "beta": params[0], "gamma": params[1],
                          "S0": s0, "I0": i0, "R0": r0, "days": days, "dt": dt})
        return population - model.run_simulation()["S"]
    if model_name == "SEIR":
        model = SEIRModel({"N": population, "beta": params[0], "sigma": params[1],
                           "gamma": params[2], "r": 1.0, "S0": s0, "E0": 0.0,
                           "I0": i0, "R0": r0, "days": days, "dt": dt})
        return population - model.run_simulation()["S"]
    raise ValueError(f"unknown model {model_name!r}")


class ParameterEstimator:
    """Fits SI, SIR and SEIR parameters to observed cumulative cases.

    Args:
        method: "least_squares" (trust-region reflective) or "nelder-mead".
        max_iterations: maximum number of function evaluations / iterations.
        tolerance: convergence tolerance.
        dt: integration step (days) used by the models while fitting.
    """

    def __init__(self, method="least_squares", max_iterations=200, tolerance=1e-8, dt=0.2):
        if method not in SUPPORTED_METHODS:
            raise ValueError(f"method must be one of {SUPPORTED_METHODS}, got {method!r}")
        self.method = method
        self.max_iterations = check_int("max_iterations", max_iterations, minimum=1)
        self.tolerance = check_number("tolerance", tolerance, minimum=0, strict=True)
        self.dt = check_number("dt", dt, minimum=0, strict=True)

    def fit(self, model_name, observed_cumulative, population, recovered0=0.0, train_fraction=0.8):
        """Fit ``model_name`` to ``observed_cumulative`` (one value per day).

        The first ``train_fraction`` of the days is used for fitting; the remaining days
        are used as a hold-out test set for prediction accuracy.
        """
        if model_name not in PARAMETER_SPECS:
            raise ValueError(f"unsupported model {model_name!r}")
        observed = np.asarray(observed_cumulative, dtype=float)
        if observed.ndim != 1 or observed.size < 4:
            raise ValueError("at least 4 daily observations are required for fitting")
        if not np.all(np.isfinite(observed)):
            raise ValueError("observed series contains non-finite values")
        if not 0.0 < train_fraction <= 1.0:
            raise ValueError("train_fraction must lie in (0, 1]")
        population = check_number("population", population, minimum=0, strict=True)

        days = observed.size - 1
        train_len = min(observed.size, max(4, int(round(observed.size * train_fraction))))
        scale = max(float(np.max(np.abs(observed))), 1.0)
        cum0 = float(observed[0])
        specs = PARAMETER_SPECS[model_name]
        x0 = np.array([s[1] for s in specs], dtype=float)
        lower = np.array([s[2] for s in specs], dtype=float)
        upper = np.array([s[3] for s in specs], dtype=float)
        names = [s[0] for s in specs]

        def residuals(params):
            try:
                pred = run_model(model_name, params, population, cum0, recovered0,
                                 days, self.dt)
            except ValueError:
                return np.full(train_len, PENALTY)
            res = (pred[:train_len] - observed[:train_len]) / scale
            if not np.all(np.isfinite(res)):
                return np.full(train_len, PENALTY)
            return res

        if self.method == "least_squares":
            opt = least_squares(residuals, x0, bounds=(lower, upper),
                                max_nfev=self.max_iterations, xtol=self.tolerance,
                                ftol=self.tolerance, gtol=self.tolerance)
            params = np.clip(opt.x, lower, upper)
            success, message, nfev = bool(opt.success), str(opt.message), int(opt.nfev)
        else:
            def sse(p):
                res = residuals(p)
                return float(np.dot(res, res))

            opt = minimize(sse, x0, method="Nelder-Mead", bounds=list(zip(lower, upper)),
                           options={"maxiter": self.max_iterations, "xatol": self.tolerance,
                                    "fatol": self.tolerance})
            params = np.clip(opt.x, lower, upper)
            success, message, nfev = bool(opt.success), str(opt.message), int(opt.nfev)

        errors = self._standard_errors(residuals, params, upper)
        try:
            predicted = run_model(model_name, params, population, cum0, recovered0, days, self.dt)
        except ValueError as exc:
            logger.error("Prediction with fitted %s parameters failed: %s", model_name, exc)
            predicted = np.full(observed.size, np.nan)

        train_errors = prediction_errors(observed[:train_len], predicted[:train_len])
        if train_len < observed.size:
            test_errors = prediction_errors(observed[train_len:], predicted[train_len:])
        else:
            test_errors = PredictionEvaluation(float("nan"), float("nan"))

        estimates = [ParameterEstimate(name, float(value), float(err))
                     for name, value, err in zip(names, params, errors)]
        logger.info("Fitted %s: %s (success=%s)", model_name,
                    ", ".join(f"{e.parameter_name}={e.fitted_value:.5g}" for e in estimates),
                    success)
        return FitResult(model_name=model_name, estimates=estimates, predicted=predicted,
                         train_length=train_len, train_errors=train_errors,
                         test_errors=test_errors, success=success, message=message,
                         n_evaluations=nfev,
                         parameters={e.parameter_name: e.fitted_value for e in estimates})

    @staticmethod
    def _standard_errors(residual_fn, params, upper):
        """Standard errors from the finite-difference Jacobian: sqrt(diag(s^2 (J'J)^-1))."""
        params = np.asarray(params, dtype=float)
        base = residual_fn(params)
        n_obs, n_par = base.size, params.size
        jac = np.zeros((n_obs, n_par))
        for j in range(n_par):
            h = max(1e-6 * abs(params[j]), 1e-8)
            h = h if params[j] + h <= upper[j] else -h
            shifted = params.copy()
            shifted[j] += h
            jac[:, j] = (residual_fn(shifted) - base) / h
        dof = max(n_obs - n_par, 1)
        s2 = float(np.dot(base, base)) / dof
        try:
            cov = np.linalg.inv(jac.T @ jac) * s2
        except np.linalg.LinAlgError:
            cov = np.linalg.pinv(jac.T @ jac) * s2
        diag = np.diag(cov)
        return np.sqrt(np.where(np.isfinite(diag) & (diag >= 0), diag, np.nan))


def write_parameter_estimation(path, fits, method):
    """Write fitted parameters, standard errors and fit diagnostics to a text file."""
    lines = [
        "Parameter estimation results",
        f"Estimation method: {method}",
        "Data: cumulative confirmed cases (Hubei Province); error = standard error (+/-)",
        "",
    ]
    for name, fit in fits.items():
        lines.append(f"Model: {name}")
        for est in fit.estimates:
            err = "nan" if math.isnan(est.error) else f"{est.error:.6f}"
            lines.append(f"  {est.parameter_name} = {est.fitted_value:.6f} +/- {err}")
        if name == "SIR" and "gamma" in fit.parameters and fit.parameters["gamma"] > 0:
            lines.append(f"  estimated R0 = beta/gamma = "
                         f"{fit.parameters['beta'] / fit.parameters['gamma']:.4f}")
        if name == "SEIR" and fit.parameters.get("gamma", 0) > 0:
            lines.append(f"  estimated R0 = beta/gamma = "
                         f"{fit.parameters['beta'] / fit.parameters['gamma']:.4f} (contact rate 1)")
        lines.append(f"  optimizer: success={fit.success}, evaluations={fit.n_evaluations}, "
                     f"message={fit.message}")
        lines.append(f"  training MSE = {fit.train_errors.mse:.6f}, MAE = {fit.train_errors.mae:.6f}")
        lines.append("")
    return write_text_lines(path, lines)
