"""Parameter estimation for SI, SIR and SEIR models fitted to observed daily data."""
import logging
import math
from dataclasses import dataclass, field
from typing import Optional

import numpy as np
from scipy.optimize import least_squares, minimize

from models.si_model import SIModel
from models.sir_model import SIRModel
from models.seir_model import SEIRModel
from validation import is_real

logger = logging.getLogger(__name__)

DT_FIT = 0.1

# Parameter names, starting values, bounds, and the observed series used in the residuals.
MODEL_SPECS = {
    "SI": {
        "params": ["beta_eff"],
        "x0": [0.2],
        "bounds": ([1e-6], [5.0]),
        "fit_series": ["I"],
    },
    "SIR": {
        "params": ["beta", "gamma"],
        "x0": [0.2, 0.1],
        "bounds": ([1e-6, 1e-6], [5.0, 5.0]),
        "fit_series": ["I", "R"],
    },
    "SEIR": {
        "params": ["beta_eff", "sigma", "gamma"],
        "x0": [0.3, 0.2, 0.1],
        "bounds": ([1e-6, 1e-3, 1e-3], [5.0, 2.0, 2.0]),
        "fit_series": ["I", "R"],
    },
}


@dataclass
class EstimationResult:
    """Outcome of fitting one model to the observed data."""
    model_name: str
    fitted_parameters: dict
    estimation_error: float          # RMSE of the infectious series over the fit window
    mse: float
    mae: float
    std_errors: dict = field(default_factory=dict)
    success: bool = False
    n_fit: int = 0
    predicted: dict = field(default_factory=dict)
    method: str = ""
    basic_reproduction_number: Optional[float] = None


def compute_mse_mae(observed, predicted):
    """Mean squared error and mean absolute error between two equal-length series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape or obs.size == 0:
        raise ValueError("observed and predicted series must be non-empty and of equal length")
    if not (np.all(np.isfinite(obs)) and np.all(np.isfinite(pred))):
        raise ValueError("series contain non-finite values")
    error = pred - obs
    return float(np.mean(error ** 2)), float(np.mean(np.abs(error)))


def simulate_model(model_name, params, population, initial, days):
    """Simulate a model with given parameters and initial counts; returns S, E, I, R, time arrays."""
    n = int(population)
    e0 = int(round(initial["E"]))
    i0 = int(round(initial["I"]))
    r0 = int(round(initial["R"]))
    if model_name == "SI":
        model = SIModel({"N": n, "beta": params["beta_eff"], "r": 1.0,
                         "S0": n - i0, "I0": i0, "days": days, "dt": DT_FIT})
        out = model.run_simulation()
        out["E"] = np.zeros_like(out["S"])
        out["R"] = np.zeros_like(out["S"])
        return out
    if model_name == "SIR":
        model = SIRModel({"N": n, "beta": params["beta"], "gamma": params["gamma"],
                          "S0": n - i0 - r0, "I0": i0, "R0": r0, "days": days, "dt": DT_FIT})
        out = model.run_simulation()
        out["E"] = np.zeros_like(out["S"])
        return out
    if model_name == "SEIR":
        model = SEIRModel({"N": n, "beta": params["beta_eff"], "sigma": params["sigma"],
                           "gamma": params["gamma"], "r": 1.0,
                           "S0": n - e0 - i0 - r0, "E0": e0, "I0": i0, "R0": r0,
                           "days": days, "dt": DT_FIT})
        return model.run_simulation()
    raise ValueError(f"unknown model '{model_name}'")


def _standard_errors(solution, names):
    """Approximate standard errors from the Gauss-Newton covariance estimate."""
    try:
        jac = solution.jac
        m, p = jac.shape
        dof = max(m - p, 1)
        residual_variance = 2.0 * solution.cost / dof
        cov = np.linalg.pinv(jac.T @ jac) * residual_variance
        errors = np.sqrt(np.abs(np.diag(cov)))
        return {name: float(err) for name, err in zip(names, errors)}
    except (np.linalg.LinAlgError, AttributeError, ValueError):
        return {}


class ParameterEstimator:
    """Least-squares (or Nelder-Mead) fitting of SI, SIR and SEIR models."""

    METHODS = ("least_squares", "nelder_mead")

    def __init__(self, method="least_squares", tolerance=1e-8, max_iterations=500):
        if method not in self.METHODS:
            raise ValueError(f"unknown estimation method '{method}'; expected one of {self.METHODS}")
        if not is_real(tolerance) or tolerance <= 0:
            raise ValueError("tolerance must be a positive number")
        if isinstance(max_iterations, bool) or not isinstance(max_iterations, int) or max_iterations < 1:
            raise ValueError("max_iterations must be a positive integer")
        self.method = method
        self.tolerance = float(tolerance)
        self.max_iterations = int(max_iterations)

    def fit(self, model_name, observed, population, n_fit=None):
        """Fit one model to the observed dictionary of arrays (keys S, E, I, R).

        n_fit restricts the fitting window to the first n_fit days; the returned
        `predicted` arrays cover the full observed period.
        """
        if model_name not in MODEL_SPECS:
            raise ValueError(f"unknown model '{model_name}'")
        total = len(observed["I"])
        n_fit = total if n_fit is None else int(n_fit)
        if not 2 <= n_fit <= total:
            raise ValueError(f"n_fit must lie in [2, {total}], got {n_fit}")
        days = total - 1
        initial = {k: float(observed[k][0]) for k in ("E", "I", "R")}
        spec = MODEL_SPECS[model_name]
        names = spec["params"]
        fit_series = spec["fit_series"]
        scales = {k: max(float(np.max(np.abs(observed[k][:n_fit]))), 1.0) for k in fit_series}

        def params_from(x):
            return {name: float(value) for name, value in zip(names, x)}

        def residuals(x):
            sim = simulate_model(model_name, params_from(x), population, initial, days)
            return np.concatenate([
                (sim[k][:n_fit] - observed[k][:n_fit]) / scales[k] for k in fit_series
            ])

        lower = np.array(spec["bounds"][0], dtype=float)
        upper = np.array(spec["bounds"][1], dtype=float)
        x0 = np.array(spec["x0"], dtype=float)
        tol = max(self.tolerance, 1e-15)

        if self.method == "least_squares":
            solution = least_squares(residuals, x0, bounds=(lower, upper), xtol=tol,
                                     ftol=tol, gtol=tol, max_nfev=self.max_iterations)
            x = solution.x
            success = bool(solution.success)
            std_errors = _standard_errors(solution, names)
        else:
            def loss(x):
                r = residuals(x)
                return float(np.dot(r, r))

            solution = minimize(loss, x0, method="Nelder-Mead",
                                bounds=list(zip(lower, upper)),
                                options={"xatol": tol, "fatol": tol, "maxiter": self.max_iterations})
            x = solution.x
            success = bool(solution.success)
            std_errors = {}

        fitted = params_from(x)
        predicted = simulate_model(model_name, fitted, population, initial, days)
        mse, mae = compute_mse_mae(observed["I"][:n_fit], predicted["I"][:n_fit])
        rmse = math.sqrt(mse)
        r0 = None
        if model_name == "SIR" and fitted["gamma"] > 0:
            r0 = fitted["beta"] / fitted["gamma"]
        if model_name == "SEIR" and fitted["gamma"] > 0:
            r0 = fitted["beta_eff"] / fitted["gamma"]
        logger.info("fitted %s: %s (RMSE on infectious series %.2f)", model_name, fitted, rmse)
        return EstimationResult(
            model_name=model_name,
            fitted_parameters=fitted,
            estimation_error=rmse,
            mse=mse,
            mae=mae,
            std_errors=std_errors,
            success=success,
            n_fit=n_fit,
            predicted=predicted,
            method=self.method,
            basic_reproduction_number=r0,
        )

    def fit_all(self, observed, population, n_fit=None):
        """Fit SI, SIR and SEIR; models that fail are logged and omitted."""
        results = {}
        for name in MODEL_SPECS:
            try:
                results[name] = self.fit(name, observed, population, n_fit)
            except ValueError as exc:
                logger.error("parameter estimation for %s failed: %s", name, exc)
        return results


def write_estimation_report(path, results, estimator, n_points, population):
    """Write fitted values, standard errors and error metrics to a text file."""
    from pathlib import Path

    lines = [
        "Parameter estimation results",
        f"Method: {estimator.method}, tolerance: {estimator.tolerance:g}, "
        f"max iterations: {estimator.max_iterations}",
        f"Observed days: {n_points}, population N: {population}",
        "Fitted on: infectious (I) and recovered (R) series; S, E, I, R derived from data.",
        "",
    ]
    if not results:
        lines.append("No model could be fitted.")
    for name, res in results.items():
        lines.append(f"[{name}]")
        for key, value in res.fitted_parameters.items():
            err = res.std_errors.get(key)
            err_text = f" +/- {err:.6g}" if err is not None else ""
            lines.append(f"  {key} = {value:.6g}{err_text}")
        if res.basic_reproduction_number is not None:
            lines.append(f"  R0 = {res.basic_reproduction_number:.4f}")
        lines.append(f"  RMSE (I, fit window) = {res.estimation_error:.4f}")
        lines.append(f"  MSE (I, fit window) = {res.mse:.4f}")
        lines.append(f"  MAE (I, fit window) = {res.mae:.4f}")
        lines.append(f"  converged = {res.success}")
        lines.append("")
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(out)
