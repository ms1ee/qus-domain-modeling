"""Parameter estimation for the SIR and SEIR models fitted to observed epidemic data."""

import logging
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import differential_evolution, least_squares, minimize

from validation import require_positive, require_positive_int

logger = logging.getLogger(__name__)

SUPPORTED_ALGORITHMS = ("least_squares", "nelder-mead", "differential_evolution")


@dataclass
class EstimationResult:
    """Fitted parameters of one model obtained with one algorithm."""

    model_name: str
    algorithm: str
    parameter_names: list
    fitted_values: list
    errors: list
    cost: float
    success: bool
    extra: dict = field(default_factory=dict)

    def as_dict(self):
        """Return {parameter name: fitted value}."""
        return dict(zip(self.parameter_names, self.fitted_values))

    def value_of(self, name):
        """Return the fitted value of the named parameter."""
        return self.as_dict()[name]


def _sir_rhs(y, t, beta, gamma, population):
    s, i, r = y
    infection = beta * s * i / population
    return [-infection, infection - gamma * i, gamma * i]


def _seir_rhs(y, t, beta, sigma, gamma, population):
    s, e, i, r = y
    infection = beta * s * i / population
    return [-infection, infection - sigma * e, sigma * e - gamma * i, gamma * i]


def _sanitize(residual):
    """Replace non-finite residuals with large finite values so optimizers can proceed."""
    return np.nan_to_num(np.asarray(residual, dtype=float), nan=1e3, posinf=1e3, neginf=-1e3)


def _standard_errors(residual_fn, x, residual, rel_step=1e-4):
    """Asymptotic standard errors from a finite-difference Jacobian of the residuals."""
    n_obs, n_par = residual.size, x.size
    jac = np.zeros((n_obs, n_par))
    for j in range(n_par):
        step = rel_step * max(1.0, abs(x[j]))
        x_plus = x.copy()
        x_plus[j] += step
        x_minus = x.copy()
        x_minus[j] -= step
        jac[:, j] = (_sanitize(residual_fn(x_plus)) - _sanitize(residual_fn(x_minus))) / (2 * step)
    dof = max(n_obs - n_par, 1)
    variance = float(residual @ residual) / dof
    try:
        covariance = variance * np.linalg.pinv(jac.T @ jac)
        return np.sqrt(np.clip(np.diag(covariance), 0.0, None))
    except np.linalg.LinAlgError:
        return np.full(n_par, np.nan)


class ParameterEstimator:
    """Fits model parameters with a selectable optimization algorithm."""

    def __init__(self, algorithm="least_squares", max_iterations=300, tolerance=1e-8, seed=42):
        if algorithm not in SUPPORTED_ALGORITHMS:
            raise ValueError(f"unsupported algorithm {algorithm!r}; "
                             f"choose from {SUPPORTED_ALGORITHMS}")
        self.algorithm = algorithm
        self.max_iterations = require_positive_int("max_iterations", max_iterations)
        self.tolerance = require_positive("tolerance", tolerance)
        self.seed = seed

    def fit(self, residual_fn, initial, lower, upper, names, model_name):
        """Minimize the sum of squared residuals within bounds and return an EstimationResult."""
        x0 = np.asarray(initial, dtype=float)
        lb = np.asarray(lower, dtype=float)
        ub = np.asarray(upper, dtype=float)
        bounds = list(zip(lb, ub))

        def cost(x):
            r = _sanitize(residual_fn(x))
            return float(r @ r)

        if self.algorithm == "least_squares":
            res = least_squares(lambda x: _sanitize(residual_fn(x)), x0, bounds=(lb, ub),
                                max_nfev=self.max_iterations, xtol=self.tolerance,
                                ftol=self.tolerance, gtol=self.tolerance)
            x = res.x
            success = bool(res.success)
        elif self.algorithm == "nelder-mead":
            res = minimize(cost, x0, method="Nelder-Mead", bounds=bounds,
                           options={"maxiter": self.max_iterations,
                                    "maxfev": self.max_iterations * 4,
                                    "xatol": self.tolerance, "fatol": self.tolerance})
            x = res.x
            success = bool(res.success)
        else:
            res = differential_evolution(cost, bounds, maxiter=self.max_iterations,
                                         tol=self.tolerance, seed=self.seed)
            x = res.x
            success = bool(res.success)

        x = np.clip(x, lb, ub)
        residual = _sanitize(residual_fn(x))
        errors = _standard_errors(residual_fn, x, residual)
        return EstimationResult(model_name=model_name, algorithm=self.algorithm,
                                parameter_names=list(names), fitted_values=[float(v) for v in x],
                                errors=[float(e) for e in errors],
                                cost=float(residual @ residual), success=success)


def make_sir_residual(observed_i, observed_r, population):
    """Residual function for SIR parameters (beta, gamma) fitted to I and R series."""
    obs_i = np.asarray(observed_i, dtype=float)
    obs_r = np.asarray(observed_r, dtype=float)
    if obs_i.size != obs_r.size or obs_i.size < 3:
        raise ValueError("observed series must have equal length of at least 3")
    population = require_positive("population", population)
    t = np.arange(obs_i.size, dtype=float)
    i0 = max(float(obs_i[0]), 0.0)
    r0 = max(float(obs_r[0]), 0.0)
    s0 = max(population - i0 - r0, 0.0)
    scale_i = max(float(np.max(np.abs(obs_i))), 1.0)
    scale_r = max(float(np.max(np.abs(obs_r))), 1.0)

    def residual(theta):
        beta, gamma = theta
        sol = odeint(_sir_rhs, [s0, i0, r0], t, args=(beta, gamma, population))
        return np.concatenate([(sol[:, 1] - obs_i) / scale_i, (sol[:, 2] - obs_r) / scale_r])

    return residual


def make_seir_residual(observed_e, observed_i, observed_r, population):
    """Residual function for SEIR parameters (beta_effective, sigma, gamma) fitted to I and R.

    beta_effective is beta * contact rate, i.e. the coefficient of S*I/N in the ODE.
    """
    obs_e = np.asarray(observed_e, dtype=float)
    obs_i = np.asarray(observed_i, dtype=float)
    obs_r = np.asarray(observed_r, dtype=float)
    if not (obs_e.size == obs_i.size == obs_r.size) or obs_i.size < 3:
        raise ValueError("observed series must have equal length of at least 3")
    population = require_positive("population", population)
    t = np.arange(obs_i.size, dtype=float)
    e0 = max(float(obs_e[0]), 0.0)
    i0 = max(float(obs_i[0]), 0.0)
    r0 = max(float(obs_r[0]), 0.0)
    s0 = max(population - e0 - i0 - r0, 0.0)
    scale_i = max(float(np.max(np.abs(obs_i))), 1.0)
    scale_r = max(float(np.max(np.abs(obs_r))), 1.0)

    def residual(theta):
        beta, sigma, gamma = theta
        sol = odeint(_seir_rhs, [s0, e0, i0, r0], t, args=(beta, sigma, gamma, population))
        return np.concatenate([(sol[:, 2] - obs_i) / scale_i, (sol[:, 3] - obs_r) / scale_r])

    return residual


def estimate_sir(observed_i, observed_r, population, algorithms=SUPPORTED_ALGORITHMS,
                 max_iterations=300, tolerance=1e-8, seed=42):
    """Estimate SIR parameters with each requested algorithm. Returns a list of results."""
    residual = make_sir_residual(observed_i, observed_r, population)
    results = []
    for algorithm in algorithms:
        try:
            estimator = ParameterEstimator(algorithm, max_iterations, tolerance, seed)
            results.append(estimator.fit(residual, [0.2, 0.1], [1e-4, 1e-4], [2.0, 2.0],
                                         ["beta", "gamma"], "SIR"))
        except Exception as exc:  # keep going with the remaining algorithms
            logger.warning("SIR estimation with %s failed: %s", algorithm, exc)
    return results


def estimate_seir(observed_e, observed_i, observed_r, population,
                  algorithms=SUPPORTED_ALGORITHMS, max_iterations=300, tolerance=1e-8, seed=42):
    """Estimate SEIR parameters with each requested algorithm. Returns a list of results."""
    residual = make_seir_residual(observed_e, observed_i, observed_r, population)
    results = []
    for algorithm in algorithms:
        try:
            estimator = ParameterEstimator(algorithm, max_iterations, tolerance, seed)
            results.append(estimator.fit(residual, [0.3, 0.2, 0.1], [1e-4, 1e-3, 1e-4],
                                         [5.0, 2.0, 2.0],
                                         ["beta_effective", "sigma", "gamma"], "SEIR"))
        except Exception as exc:
            logger.warning("SEIR estimation with %s failed: %s", algorithm, exc)
    return results


def best_result(results):
    """Return the result with the smallest cost, or None if the list is empty."""
    if not results:
        return None
    return min(results, key=lambda res: res.cost)


def write_estimation_file(path, groups, best, n_points, population):
    """Write fitted parameters, standard errors and derived quantities to a text file.

    Args:
        groups: dict model name -> list of EstimationResult.
        best: dict model name -> best EstimationResult (or None).
    """
    lines = [
        "Parameter estimation results",
        f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
        f"Number of observed days: {n_points}",
        f"Population N: {population:.0f}",
        "Errors are asymptotic standard errors from the residual Jacobian.",
        "",
    ]
    for model_name, results in groups.items():
        lines.append(f"[{model_name}]")
        if not results:
            lines.append("  no successful estimation")
            lines.append("")
            continue
        for res in results:
            marker = " (best)" if best.get(model_name) is res else ""
            lines.append(f"  algorithm: {res.algorithm}{marker}  cost: {res.cost:.6g}  "
                         f"converged: {res.success}")
            for name, value, error in zip(res.parameter_names, res.fitted_values, res.errors):
                rel = abs(error / value) * 100 if value != 0 and np.isfinite(error) else float("nan")
                lines.append(f"    {name} = {value:.6g} +/- {error:.3g} "
                             f"(relative error {rel:.2f}%)")
            if model_name == "SIR" and res.fitted_values[1] > 0:
                r0 = res.fitted_values[0] / res.fitted_values[1]
                lines.append(f"    basic reproduction number beta/gamma = {r0:.4f}")
            lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return str(path)
