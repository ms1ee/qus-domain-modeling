"""Parameter estimation for SI, SIR and SEIR models fitted to observed data.

Two optimizers are available: scipy least_squares (default) and Nelder-Mead.
Standard errors are obtained from the Gauss-Newton covariance approximation
using a numerical Jacobian at the optimum.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares, minimize

from validation import require_positive

logger = logging.getLogger(__name__)

SUPPORTED_METHODS = ("least_squares", "nelder-mead")


@dataclass
class EstimationResult:
    """One fitted parameter with its standard error."""

    parameter_name: str
    fitted_value: float
    error: float
    relative_error: float


@dataclass
class FitReport:
    """Result of fitting one model to observations."""

    model_name: str
    parameters: List[EstimationResult]
    rmse: float
    success: bool
    message: str
    predictions: Dict[str, np.ndarray] = field(default_factory=dict)
    derived: Dict[str, float] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Forward models used for prediction and fitting
# ---------------------------------------------------------------------------
def _solve(rhs: Callable[[float, np.ndarray], List[float]], y0: List[float], n_points: int):
    """Solve an ODE sampled at integer days 0..n_points-1; None on failure."""
    t_eval = np.arange(n_points, dtype=float)
    try:
        sol = solve_ivp(
            rhs, (0.0, float(n_points - 1)), y0, t_eval=t_eval,
            method="LSODA", rtol=1e-6, atol=1e-6,
        )
    except Exception as exc:  # solver failures are treated as infeasible parameters
        logger.debug("ODE solver error: %s", exc)
        return None
    if not sol.success or sol.y.shape[1] != n_points:
        return None
    return sol.y


def predict_si(beta_eff: float, population: float, i0: float, n_points: int) -> Optional[Dict[str, np.ndarray]]:
    """SI prediction with effective rate beta_eff = beta * r."""
    def rhs(_t: float, y: np.ndarray) -> List[float]:
        new = beta_eff * y[0] * y[1] / population
        return [-new, new]

    sol = _solve(rhs, [population - i0, i0], n_points)
    if sol is None:
        return None
    return {"S": sol[0], "I": sol[1]}


def predict_sir(
    beta: float, gamma: float, population: float, i0: float, r0: float, n_points: int
) -> Optional[Dict[str, np.ndarray]]:
    """SIR prediction for the given rates and initial conditions."""
    def rhs(_t: float, y: np.ndarray) -> List[float]:
        new = beta * y[0] * y[1] / population
        return [-new, new - gamma * y[1], gamma * y[1]]

    sol = _solve(rhs, [population - i0 - r0, i0, r0], n_points)
    if sol is None:
        return None
    return {"S": sol[0], "I": sol[1], "R": sol[2]}


def predict_seir(
    beta: float, sigma: float, gamma: float, population: float,
    i0: float, r0: float, n_points: int, e0: float = 0.0,
) -> Optional[Dict[str, np.ndarray]]:
    """SEIR prediction; beta is the effective contact rate beta * r."""
    def rhs(_t: float, y: np.ndarray) -> List[float]:
        new = beta * y[0] * y[2] / population
        return [-new, new - sigma * y[1], sigma * y[1] - gamma * y[2], gamma * y[2]]

    sol = _solve(rhs, [population - e0 - i0 - r0, e0, i0, r0], n_points)
    if sol is None:
        return None
    return {"S": sol[0], "E": sol[1], "I": sol[2], "R": sol[3]}


# ---------------------------------------------------------------------------
# Estimator
# ---------------------------------------------------------------------------
def _check_series(*arrays: np.ndarray) -> int:
    """Validate that observation arrays share a length >= 2 and are finite."""
    lengths = {len(a) for a in arrays}
    if len(lengths) != 1:
        raise ValueError("observation series must have equal lengths")
    n = lengths.pop()
    if n < 2:
        raise ValueError("at least two observations are required for fitting")
    for a in arrays:
        if not np.all(np.isfinite(a)):
            raise ValueError("observations contain non-finite values")
    return n


def _numerical_jacobian(fn: Callable[[np.ndarray], np.ndarray], x: np.ndarray,
                        upper: np.ndarray) -> np.ndarray:
    """Forward-difference Jacobian (backward at the upper bound)."""
    f0 = fn(x)
    jac = np.zeros((f0.size, x.size))
    for i in range(x.size):
        step = 1e-6 * max(abs(x[i]), 1e-3)
        x_step = x.copy()
        x_step[i] = x[i] + step if x[i] + step <= upper[i] else x[i] - step
        jac[:, i] = (fn(x_step) - f0) / (x_step[i] - x[i])
    return jac


class ParameterEstimator:
    """Fits SI, SIR and SEIR models to observed cumulative and active case data."""

    def __init__(self, method: str = "least_squares", tolerance: float = 1e-8,
                 max_iterations: int = 500) -> None:
        method = str(method).lower()
        if method not in SUPPORTED_METHODS:
            raise ValueError(f"unsupported method {method!r}; choose from {SUPPORTED_METHODS}")
        self.method = method
        self.tolerance = require_positive("tolerance", tolerance)
        self.max_iterations = int(max_iterations)
        if self.max_iterations < 1:
            raise ValueError("max_iterations must be positive")

    def _fit(self, residual_fn: Callable[[np.ndarray], np.ndarray], x0: List[float],
             lower: List[float], upper: List[float], scale: float) -> Dict[str, Any]:
        """Run the optimizer and return parameters, standard errors and diagnostics."""
        lower_arr = np.asarray(lower, dtype=float)
        upper_arr = np.asarray(upper, dtype=float)
        start = np.clip(np.asarray(x0, dtype=float), lower_arr + 1e-9, upper_arr - 1e-9)

        def scaled(x: np.ndarray) -> np.ndarray:
            res = residual_fn(x) / scale
            return np.nan_to_num(res, nan=1e3, posinf=1e3, neginf=-1e3)

        if self.method == "least_squares":
            sol = least_squares(
                scaled, start, bounds=(lower_arr, upper_arr),
                xtol=self.tolerance, ftol=self.tolerance, gtol=self.tolerance,
                max_nfev=self.max_iterations,
            )
            x, success, message = sol.x, bool(sol.success), str(sol.message)
        else:
            sol = minimize(
                lambda x: float(np.sum(scaled(x) ** 2)), start, method="Nelder-Mead",
                bounds=list(zip(lower_arr, upper_arr)),
                options={"xatol": self.tolerance, "fatol": self.tolerance,
                         "maxiter": self.max_iterations, "maxfev": 4 * self.max_iterations},
            )
            x, success, message = sol.x, bool(sol.success), str(sol.message)

        residuals = scaled(x)
        dof = max(residuals.size - x.size, 1)
        s2 = float(np.sum(residuals ** 2)) / dof
        jac = _numerical_jacobian(scaled, x, upper_arr)
        try:
            cov = s2 * np.linalg.pinv(jac.T @ jac)
            std_errors = np.sqrt(np.abs(np.diag(cov)))
        except np.linalg.LinAlgError:
            std_errors = np.full(x.size, np.nan)
        rmse = float(np.sqrt(np.mean(residual_fn(x) ** 2)))
        return {"x": x, "se": std_errors, "rmse": rmse, "success": success, "message": message}

    @staticmethod
    def _make_report(model_name: str, names: List[str], fit: Dict[str, Any],
                     predictions: Optional[Dict[str, np.ndarray]],
                     derived: Optional[Dict[str, float]] = None) -> FitReport:
        params = []
        for i, name in enumerate(names):
            value = float(fit["x"][i])
            error = float(fit["se"][i])
            relative = error / abs(value) if value != 0 else float("nan")
            params.append(EstimationResult(name, value, error, relative))
        return FitReport(
            model_name=model_name,
            parameters=params,
            rmse=fit["rmse"],
            success=fit["success"],
            message=fit["message"],
            predictions=predictions or {},
            derived=derived or {},
        )

    def fit_si(self, cumulative: np.ndarray, population: float) -> FitReport:
        """Fit the SI model (beta_eff = beta * r) to cumulative confirmed cases."""
        data = np.asarray(cumulative, dtype=float)
        n = _check_series(data)
        i0 = max(float(data[0]), 1.0)

        def residual(x: np.ndarray) -> np.ndarray:
            pred = predict_si(x[0], population, i0, n)
            if pred is None:
                return np.full(n, 1e6)
            return pred["I"] - data

        scale = max(float(np.max(np.abs(data))), 1.0)
        fit = self._fit(residual, [0.3], [1e-6], [10.0], scale)
        predictions = predict_si(fit["x"][0], population, i0, n)
        return self._make_report("SI", ["beta_eff"], fit, predictions)

    def fit_sir(self, observed_i: np.ndarray, observed_r: np.ndarray,
                population: float) -> FitReport:
        """Fit SIR (beta, gamma) to active infected and removed counts."""
        i_obs = np.asarray(observed_i, dtype=float)
        r_obs = np.asarray(observed_r, dtype=float)
        n = _check_series(i_obs, r_obs)
        i0 = max(float(i_obs[0]), 1.0)
        r0 = max(float(r_obs[0]), 0.0)

        def residual(x: np.ndarray) -> np.ndarray:
            pred = predict_sir(x[0], x[1], population, i0, r0, n)
            if pred is None:
                return np.full(2 * n, 1e6)
            return np.concatenate([pred["I"] - i_obs, pred["R"] - r_obs])

        scale = max(float(np.max(np.abs(np.concatenate([i_obs, r_obs])))), 1.0)
        fit = self._fit(residual, [0.3, 0.1], [1e-6, 1e-6], [10.0, 5.0], scale)
        beta, gamma = float(fit["x"][0]), float(fit["x"][1])
        predictions = predict_sir(beta, gamma, population, i0, r0, n)
        derived = {"R0": beta / gamma if gamma > 0 else float("inf")}
        return self._make_report("SIR", ["beta", "gamma"], fit, predictions, derived)

    def fit_seir(self, observed_i: np.ndarray, observed_r: np.ndarray,
                 population: float) -> FitReport:
        """Fit SEIR (beta_eff, sigma, gamma) to active infected and removed counts."""
        i_obs = np.asarray(observed_i, dtype=float)
        r_obs = np.asarray(observed_r, dtype=float)
        n = _check_series(i_obs, r_obs)
        i0 = max(float(i_obs[0]), 1.0)
        r0 = max(float(r_obs[0]), 0.0)

        def residual(x: np.ndarray) -> np.ndarray:
            pred = predict_seir(x[0], x[1], x[2], population, i0, r0, n)
            if pred is None:
                return np.full(2 * n, 1e6)
            return np.concatenate([pred["I"] - i_obs, pred["R"] - r_obs])

        scale = max(float(np.max(np.abs(np.concatenate([i_obs, r_obs])))), 1.0)
        fit = self._fit(
            residual, [0.3, 0.2, 0.1], [1e-6, 1e-3, 1e-6], [10.0, 5.0, 5.0], scale
        )
        beta, sigma, gamma = (float(v) for v in fit["x"])
        predictions = predict_seir(beta, sigma, gamma, population, i0, r0, n)
        derived = {"R0": beta / gamma if gamma > 0 else float("inf")}
        return self._make_report("SEIR", ["beta_eff", "sigma", "gamma"], fit, predictions, derived)

    def fit_all(self, observed: Dict[str, np.ndarray], population: float) -> Dict[str, FitReport]:
        """Fit SI, SIR and SEIR; a failing model is reported but does not stop the others."""
        specs: List[Tuple[str, Callable[[], FitReport]]] = [
            ("SI", lambda: self.fit_si(observed["C"], population)),
            ("SIR", lambda: self.fit_sir(observed["I"], observed["R"], population)),
            ("SEIR", lambda: self.fit_seir(observed["I"], observed["R"], population)),
        ]
        reports: Dict[str, FitReport] = {}
        for name, runner in specs:
            try:
                reports[name] = runner()
                logger.info("%s fit finished: success=%s", name, reports[name].success)
            except Exception as exc:
                logger.error("%s fit failed: %s", name, exc)
                reports[name] = FitReport(name, [], float("nan"), False, str(exc))
        return reports


def write_estimation_report(
    path: Union[str, Path],
    reports: Dict[str, FitReport],
    estimator: ParameterEstimator,
    population: float,
    n_points: int,
) -> Path:
    """Write fitted parameter values, standard errors and fit statistics to a text file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Parameter estimation results",
        f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
        f"Method: {estimator.method}",
        f"Tolerance: {estimator.tolerance:g}",
        f"Population N: {population:,.0f}",
        f"Number of observed days: {n_points}",
        "Observations: SI <- cumulative confirmed; SIR/SEIR <- active infected I and removed R",
        "",
    ]
    for name in ("SI", "SIR", "SEIR"):
        report = reports.get(name)
        lines.append(f"{name} model")
        lines.append("-" * (len(name) + 6))
        if report is None or not report.parameters:
            lines.append(f"  Fit not available: {report.message if report else 'not run'}")
            lines.append("")
            continue
        lines.append("  parameter        fitted value       std. error     relative error")
        for param in report.parameters:
            lines.append(
                f"  {param.parameter_name:<15s}{param.fitted_value:>16.6g}"
                f"{param.error:>16.6g}{param.relative_error:>16.6g}"
            )
        for key, value in report.derived.items():
            lines.append(f"  {key} = {value:.4f}")
        lines.append(f"  RMSE (data units) = {report.rmse:.4f}")
        lines.append(f"  Optimizer success = {report.success} ({report.message})")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
