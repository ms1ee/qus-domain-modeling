"""Parameter estimation for SIR and SEIR models fitted to Hubei COVID-19 data.

Least-squares fitting (scipy.optimize.least_squares) matches the simulated
infectious and recovered series to the observed ones. Standard errors come
from the Gauss-Newton covariance approximation sigma^2 (J^T J)^-1.
"""

import logging
from dataclasses import dataclass

import numpy as np
from scipy.optimize import least_squares

from models.numerics import check_positive, check_time_settings, rk4_integrate
from reporting import write_lines

LOGGER = logging.getLogger(__name__)

SUPPORTED_ALGORITHMS = ("trf", "dogbox")


@dataclass
class ParameterEstimate:
    """One fitted parameter with its standard error."""

    parameter_name: str
    estimated_value: float
    error: float


@dataclass
class FitResult:
    """Outcome of fitting one model to the data."""

    model_name: str
    estimates: list
    initial_state: dict
    population: float
    fit_dt: float
    days: int
    rmse: float
    success: bool
    algorithm: str

    @property
    def values(self):
        """Mapping from parameter name to estimated value."""
        return {est.parameter_name: est.estimated_value for est in self.estimates}


def _sir_rhs(y, beta, gamma, population):
    susceptible, infectious, _recovered = y
    infection = beta * susceptible * infectious / population
    return np.array([-infection, infection - gamma * infectious, gamma * infectious])


def _seir_rhs(y, beta, sigma, gamma, population):
    susceptible, exposed, infectious, _recovered = y
    infection = beta * susceptible * infectious / population
    return np.array([
        -infection,
        infection - sigma * exposed,
        sigma * exposed - gamma * infectious,
        gamma * infectious,
    ])


def _observed(daily, columns):
    """Extract validated observation arrays from the daily table."""
    missing = [name for name in columns if name not in daily.columns]
    if missing:
        raise ValueError(f"daily data lacks columns: {missing}")
    if len(daily) < 5:
        raise ValueError("at least 5 days of data are required for fitting")
    arrays = {name: daily[name].to_numpy(dtype=float) for name in columns}
    for name, values in arrays.items():
        if not np.all(np.isfinite(values)):
            raise ValueError(f"observed series '{name}' contains non-finite values")
    return arrays


class ParameterEstimator:
    """Least-squares estimator for SIR and SEIR parameters."""

    def __init__(self, algorithm="trf", convergence_tolerance=1e-10, fit_dt=0.5):
        if algorithm not in SUPPORTED_ALGORITHMS:
            raise ValueError(f"algorithm must be one of {SUPPORTED_ALGORITHMS}")
        self.algorithm = algorithm
        self.convergence_tolerance = check_positive(
            "convergence_tolerance", convergence_tolerance)
        _, self.fit_dt = check_time_settings(1, fit_dt)

    def _solve(self, residual_fn, x0, lower, upper):
        """Run least squares and return (estimates, std errors, success, scaled RMSE)."""
        tol = self.convergence_tolerance
        result = least_squares(
            residual_fn, np.asarray(x0, dtype=float),
            bounds=(np.asarray(lower, float), np.asarray(upper, float)),
            method=self.algorithm, xtol=tol, ftol=tol, gtol=tol,
            x_scale="jac", max_nfev=5000)
        if not result.success:
            LOGGER.warning("least_squares reports no full convergence: %s",
                           result.message)
        dof = max(result.fun.size - result.x.size, 1)
        sigma2 = 2.0 * result.cost / dof
        try:
            covariance = np.linalg.pinv(result.jac.T @ result.jac) * sigma2
            errors = np.sqrt(np.abs(np.diag(covariance)))
        except np.linalg.LinAlgError:
            errors = np.full(result.x.size, np.nan)
        rmse = float(np.sqrt(np.mean(result.fun ** 2)))
        return result.x, errors, bool(result.success), rmse

    def estimate_sir(self, daily, population):
        """Fit beta and gamma of the SIR model to infectious and recovered data."""
        population = check_positive("population", population)
        obs = _observed(daily, ["infectious", "recovered"])
        infected_obs = obs["infectious"]
        recovered_obs = obs["recovered"]
        i0 = max(float(infected_obs[0]), 1.0)
        r0 = max(float(recovered_obs[0]), 0.0)
        s0 = population - i0 - r0
        if s0 <= 0:
            raise ValueError("initial susceptible population is not positive")
        days = len(infected_obs) - 1
        scale = max(float(np.max(infected_obs)), float(np.max(recovered_obs)), 1.0)

        def residuals(theta):
            beta, gamma = theta
            traj = rk4_integrate(
                lambda y: _sir_rhs(y, beta, gamma, population),
                [s0, i0, r0], days, self.fit_dt)
            return np.concatenate([
                (traj[:, 1] - infected_obs) / scale,
                (traj[:, 2] - recovered_obs) / scale,
            ])

        theta, errors, success, rmse = self._solve(
            residuals, [0.3, 0.1], [1e-6, 1e-6], [10.0, 10.0])
        estimates = [
            ParameterEstimate("beta", float(theta[0]), float(errors[0])),
            ParameterEstimate("gamma", float(theta[1]), float(errors[1])),
        ]
        return FitResult("SIR", estimates, {"S0": s0, "I0": i0, "R0": r0},
                         population, self.fit_dt, days, rmse * scale, success,
                         self.algorithm)

    def estimate_seir(self, daily, population):
        """Fit beta, sigma and gamma of the SEIR model to infectious and recovered data."""
        population = check_positive("population", population)
        obs = _observed(daily, ["exposed", "infectious", "recovered"])
        exposed0 = max(float(obs["exposed"][0]), 0.0)
        infected_obs = obs["infectious"]
        recovered_obs = obs["recovered"]
        i0 = max(float(infected_obs[0]), 1.0)
        r0 = max(float(recovered_obs[0]), 0.0)
        s0 = population - exposed0 - i0 - r0
        if s0 <= 0:
            raise ValueError("initial susceptible population is not positive")
        days = len(infected_obs) - 1
        scale = max(float(np.max(infected_obs)), float(np.max(recovered_obs)), 1.0)

        def residuals(theta):
            beta, sigma, gamma = theta
            traj = rk4_integrate(
                lambda y: _seir_rhs(y, beta, sigma, gamma, population),
                [s0, exposed0, i0, r0], days, self.fit_dt)
            return np.concatenate([
                (traj[:, 2] - infected_obs) / scale,
                (traj[:, 3] - recovered_obs) / scale,
            ])

        theta, errors, success, rmse = self._solve(
            residuals, [0.3, 0.2, 0.1], [1e-6] * 3, [10.0] * 3)
        estimates = [
            ParameterEstimate("beta", float(theta[0]), float(errors[0])),
            ParameterEstimate("sigma", float(theta[1]), float(errors[1])),
            ParameterEstimate("gamma", float(theta[2]), float(errors[2])),
        ]
        return FitResult("SEIR", estimates,
                         {"S0": s0, "E0": exposed0, "I0": i0, "R0": r0},
                         population, self.fit_dt, days, rmse * scale, success,
                         self.algorithm)


def write_parameter_file(fits, path):
    """Write the fitted parameters, standard errors and fit quality to ``path``."""
    lines = [
        "Parameter estimation results",
        "Data: Hubei Province COVID-19 daily compartments (infectious and recovered series fitted)",
        "",
    ]
    for fit in fits:
        lines.append(f"Model: {fit.model_name}")
        lines.append(f"Algorithm: {fit.algorithm}, converged: {'yes' if fit.success else 'no'}")
        lines.append(f"Population N: {fit.population:.0f}")
        init = ", ".join(f"{key}={value:.4f}" for key, value in fit.initial_state.items())
        lines.append(f"Initial state: {init}")
        header = f"{'Parameter':<12}{'Estimate':>16}{'Std error':>16}{'Relative error (%)':>22}"
        lines.append(header)
        for est in fit.estimates:
            rel = abs(est.error / est.estimated_value) * 100.0 if est.estimated_value else float("nan")
            lines.append(f"{est.parameter_name:<12}{est.estimated_value:>16.6f}"
                         f"{est.error:>16.6f}{rel:>22.2f}")
        values = fit.values
        r0 = values["beta"] / values["gamma"]
        lines.append(f"Basic reproduction number beta/gamma: {r0:.4f}")
        lines.append(f"RMSE (infectious + recovered, absolute counts): {fit.rmse:.4f}")
        lines.append("")
    return write_lines(path, lines)
