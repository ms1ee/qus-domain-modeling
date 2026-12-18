"""Parameter estimation for SI, SIR and SEIR models fitted to observed data.

Observed data: daily active infectious cases I and removed cases R (deaths +
recoveries). Two algorithms are supported: bounded least squares
(``least_squares``, with standard errors from the Jacobian) and bounded
Nelder-Mead simplex on the sum of squared residuals (``nelder_mead``).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares, minimize

SUPPORTED_MODELS = ("SI", "SIR", "SEIR")
SUPPORTED_ALGORITHMS = ("least_squares", "nelder_mead")
PARAMETER_NAMES = {"SI": ("beta",), "SIR": ("beta", "gamma"), "SEIR": ("beta", "sigma", "gamma")}
INITIAL_GUESS = {"SI": (0.3,), "SIR": (0.3, 0.1), "SEIR": (0.3, 0.2, 0.1)}
BOUND_LOW = 1e-6
BOUND_HIGH = 10.0


@dataclass
class EstimationResult:
    """Fitted parameters and fit errors for one model."""

    model_name: str
    fitted_beta: float
    fitted_gamma: Optional[float]
    fitted_sigma: Optional[float]
    mse: float
    mae: float
    standard_errors: Dict[str, float] = field(default_factory=dict)
    predicted_infectious: Optional[np.ndarray] = None
    converged: bool = False
    algorithm: str = ""
    n_observations: int = 0


def _unpack(model: str, theta) -> tuple:
    """Return (beta, sigma, gamma); parameters a model does not use are 0."""
    values = [float(v) for v in theta]
    if model == "SI":
        return values[0], 0.0, 0.0
    if model == "SIR":
        return values[0], 0.0, values[1]
    return values[0], values[1], values[2]


def _simulate(model: str, beta: float, sigma: float, gamma: float, population: float,
              i0: float, r0: float, n_days: int) -> np.ndarray:
    """Simulate the model; returns array (n_days, 4) with columns S, E, I, R."""
    N = float(population)
    I0 = max(float(i0), 1.0)
    R0 = max(float(r0), 0.0)
    S0 = max(N - I0 - R0, 0.0)
    y0 = [S0, 0.0, I0, R0]
    t = np.arange(n_days, dtype=float)

    def rhs(y, _t):
        S, E, I, R = y
        force = beta * S * I / N
        if model == "SI":
            return [-force, 0.0, force, 0.0]
        if model == "SIR":
            return [-force, 0.0, force - gamma * I, gamma * I]
        return [-force, force - sigma * E, sigma * E - gamma * I, gamma * I]

    solution = odeint(rhs, y0, t)
    return np.nan_to_num(solution, nan=0.0, posinf=N, neginf=0.0)


def _residuals(theta, model, target, scale, population, i0, r0) -> np.ndarray:
    """Scaled residuals between simulated and observed columns."""
    beta, sigma, gamma = _unpack(model, theta)
    sim = _simulate(model, beta, sigma, gamma, population, i0, r0, target.shape[0])
    columns = [2] if model == "SI" else [2, 3]
    residual = (sim[:, columns] - target) / scale
    return np.nan_to_num(residual.ravel(), nan=1e3, posinf=1e3, neginf=-1e3)


def _standard_errors(solution, names) -> Dict[str, float]:
    """Asymptotic standard errors from the least-squares Jacobian."""
    try:
        jac = solution.jac
        dof = max(solution.fun.size - solution.x.size, 1)
        scale2 = 2.0 * solution.cost / dof
        covariance = np.linalg.pinv(jac.T @ jac) * scale2
        errors = np.sqrt(np.clip(np.diag(covariance), 0.0, None))
    except (np.linalg.LinAlgError, ValueError, AttributeError):
        errors = np.full(len(names), np.nan)
    return {name: float(value) for name, value in zip(names, errors)}


class ParameterEstimator:
    """Fits SI, SIR or SEIR parameters to observed daily infectious and removed counts."""

    def __init__(self, algorithm: str = "least_squares", convergence_tolerance: float = 1e-8,
                 max_iterations: int = 2000):
        if algorithm not in SUPPORTED_ALGORITHMS:
            raise ValueError(f"unsupported algorithm '{algorithm}'; choose from {SUPPORTED_ALGORITHMS}")
        if convergence_tolerance <= 0:
            raise ValueError("convergence_tolerance must be positive")
        self.algorithm = algorithm
        self.convergence_tolerance = float(convergence_tolerance)
        self.max_iterations = int(max_iterations)

    def fit(self, model: str, observed_infectious, observed_recovered,
            population: float) -> EstimationResult:
        """Estimate parameters for ``model`` and return an :class:`EstimationResult`."""
        if model not in SUPPORTED_MODELS:
            raise ValueError(f"unsupported model '{model}'; choose from {SUPPORTED_MODELS}")
        if population is None or float(population) <= 0:
            raise ValueError("population must be positive")
        obs_i = np.asarray(observed_infectious, dtype=float).ravel()
        obs_r = np.asarray(observed_recovered, dtype=float).ravel()
        if obs_i.size != obs_r.size or obs_i.size < 5:
            raise ValueError("observed series must have equal length of at least 5 values")
        if not (np.all(np.isfinite(obs_i)) and np.all(np.isfinite(obs_r))):
            raise ValueError("observed series contain non-finite values")

        target = obs_i.reshape(-1, 1) if model == "SI" else np.column_stack([obs_i, obs_r])
        scale = np.maximum(np.abs(target).max(axis=0), 1.0)
        names = PARAMETER_NAMES[model]
        k = len(names)
        lower = np.full(k, BOUND_LOW)
        upper = np.full(k, BOUND_HIGH)
        x0 = np.array(INITIAL_GUESS[model], dtype=float)
        args = (model, target, scale, float(population), float(obs_i[0]), float(obs_r[0]))
        tol = self.convergence_tolerance

        if self.algorithm == "least_squares":
            solution = least_squares(_residuals, x0, bounds=(lower, upper), args=args,
                                     xtol=tol, ftol=tol, gtol=tol,
                                     max_nfev=self.max_iterations, x_scale="jac")
            theta = solution.x
            converged = bool(solution.success)
            errors = _standard_errors(solution, names)
        else:
            def objective(th):
                res = _residuals(th, *args)
                return float(np.sum(res * res))

            solution = minimize(objective, x0, method="Nelder-Mead",
                                bounds=list(zip(lower, upper)),
                                options={"xatol": tol, "fatol": tol, "maxiter": self.max_iterations})
            theta = solution.x
            converged = bool(solution.success)
            errors = {name: float("nan") for name in names}

        beta, sigma, gamma = _unpack(model, theta)
        sim = _simulate(model, beta, sigma, gamma, population, obs_i[0], obs_r[0], obs_i.size)
        predicted_i = sim[:, 2]
        diff = predicted_i - obs_i
        return EstimationResult(
            model_name=model,
            fitted_beta=beta,
            fitted_gamma=gamma if model != "SI" else None,
            fitted_sigma=sigma if model == "SEIR" else None,
            mse=float(np.mean(diff ** 2)),
            mae=float(np.mean(np.abs(diff))),
            standard_errors=errors,
            predicted_infectious=predicted_i,
            converged=converged,
            algorithm=self.algorithm,
            n_observations=int(obs_i.size),
        )


def write_estimation_report(results: List[EstimationResult], path: str,
                            algorithm: str, population: float) -> str:
    """Write fitted values, standard errors and fit errors to a text file."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    lines = [
        "Parameter estimation results",
        f"Algorithm: {algorithm}",
        f"Population N: {population:g}",
        "Observed series: daily active infectious I and removed R (deaths + recovered)",
        "",
    ]
    for result in results:
        se = result.standard_errors

        def fmt_se(name: str) -> str:
            value = se.get(name, float("nan"))
            return "n/a" if np.isnan(value) else f"{value:.6g}"

        lines.append(f"Model: {result.model_name}")
        lines.append(f"  fitted beta  = {result.fitted_beta:.6g}  (standard error {fmt_se('beta')})")
        if result.fitted_gamma is not None:
            lines.append(f"  fitted gamma = {result.fitted_gamma:.6g}  (standard error {fmt_se('gamma')})")
        if result.fitted_sigma is not None:
            lines.append(f"  fitted sigma = {result.fitted_sigma:.6g}  (standard error {fmt_se('sigma')})")
        lines.append(f"  MSE = {result.mse:.6g}   MAE = {result.mae:.6g}")
        lines.append(f"  converged = {result.converged}   observations = {result.n_observations}")
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path
