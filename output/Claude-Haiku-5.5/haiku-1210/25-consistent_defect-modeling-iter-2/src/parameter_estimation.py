"""Parameter estimation for the SIR and SEIR models fitted to observed data."""

import logging
from dataclasses import dataclass, field

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares, minimize

from utils import write_lines

logger = logging.getLogger(__name__)


@dataclass
class EstimationResult:
    """Outcome of a parameter fit."""

    model: str
    fitted_beta: float
    fitted_gamma: float
    fitted_sigma: float = None
    mse: float = float("nan")
    mae: float = float("nan")
    std_errors: dict = field(default_factory=dict)
    success: bool = False
    message: str = ""
    initial_conditions: dict = field(default_factory=dict)


def _sir_rhs(y, _t, beta, gamma, population):
    s, i, r = y
    infection = beta * s * i / population
    return [-infection, infection - gamma * i, gamma * i]


def _seir_rhs(y, _t, beta, sigma, gamma, population):
    s, e, i, _r = y
    infection = beta * s * i / population
    return [-infection, infection - sigma * e, sigma * e - gamma * i, gamma * i]


def _prepare_observations(observed_i, observed_r):
    obs_i = np.asarray(observed_i, dtype=float)
    obs_r = np.asarray(observed_r, dtype=float)
    if obs_i.ndim != 1 or obs_i.shape != obs_r.shape:
        raise ValueError("observed I and R must be 1-D arrays of equal length")
    if obs_i.size < 3:
        raise ValueError("at least three observations are required for fitting")
    if not (np.all(np.isfinite(obs_i)) and np.all(np.isfinite(obs_r))):
        raise ValueError("observations contain non-finite values")
    return obs_i, obs_r


def _numerical_jacobian(fn, x, eps=1e-6):
    """Forward-difference Jacobian of the residual function."""
    f0 = fn(x)
    jac = np.empty((f0.size, x.size))
    for j in range(x.size):
        dx = eps * max(abs(x[j]), 1.0)
        x_step = x.copy()
        x_step[j] += dx
        jac[:, j] = (fn(x_step) - f0) / dx
    return jac


class ParameterEstimator:
    """Fits SIR or SEIR parameters to observed infectious and recovered counts."""

    SUPPORTED_METHODS = ("least_squares", "nelder-mead")

    def __init__(self, method="least_squares", convergence_tolerance=1e-8):
        if method not in self.SUPPORTED_METHODS:
            raise ValueError(f"unsupported method {method!r}; choose from {self.SUPPORTED_METHODS}")
        if not convergence_tolerance > 0:
            raise ValueError("convergence_tolerance must be positive")
        self.method = method
        self.convergence_tolerance = float(convergence_tolerance)

    def _solve(self, residual_fn, x0, lower, upper):
        """Minimise the sum of squared residuals; returns (x, success, message)."""
        tol = self.convergence_tolerance
        if self.method == "least_squares":
            res = least_squares(residual_fn, x0, bounds=(lower, upper),
                                xtol=tol, ftol=tol, gtol=tol, max_nfev=2000)
            return res.x, bool(res.success), str(res.message)
        bounds = list(zip(lower, upper))
        res = minimize(lambda p: float(np.sum(residual_fn(p) ** 2)), x0,
                       method="Nelder-Mead", bounds=bounds,
                       options={"xatol": tol, "fatol": tol, "maxiter": 5000})
        return np.asarray(res.x), bool(res.success), str(res.message)

    @staticmethod
    def _standard_errors(residual_fn, x):
        """Approximate standard errors from the Gauss-Newton covariance."""
        resid = residual_fn(x)
        jac = _numerical_jacobian(residual_fn, x)
        dof = max(resid.size - x.size, 1)
        sigma2 = float(np.sum(resid ** 2) / dof)
        try:
            cov = np.linalg.pinv(jac.T @ jac) * sigma2
            return np.sqrt(np.abs(np.diag(cov)))
        except np.linalg.LinAlgError:
            return np.full(x.size, np.nan)

    def fit_sir(self, observed_i, observed_r, population):
        """Fit beta and gamma of the SIR model. Returns an EstimationResult."""
        obs_i, obs_r = _prepare_observations(observed_i, observed_r)
        pop = float(population)
        n = obs_i.size
        t = np.arange(n, dtype=float)
        i0 = max(obs_i[0], 1.0)
        r0 = max(obs_r[0], 0.0)
        s0 = pop - i0 - r0
        if s0 <= 0:
            raise ValueError("initial conditions leave no susceptible population")
        scale = max(float(np.max(np.abs(obs_i))), float(np.max(np.abs(obs_r))), 1.0)

        def simulate(params):
            beta, gamma = params
            return odeint(_sir_rhs, [s0, i0, r0], t, args=(beta, gamma, pop))

        def residuals(params):
            sol = simulate(params)
            return np.concatenate([sol[:, 1] - obs_i, sol[:, 2] - obs_r]) / scale

        x, success, message = self._solve(residuals, np.array([0.3, 0.1]),
                                          [0.0, 0.0], [5.0, 5.0])
        sol = simulate(x)
        errors = np.concatenate([sol[:, 1] - obs_i, sol[:, 2] - obs_r])
        se = self._standard_errors(residuals, x)
        logger.info("SIR fit: beta=%.6f gamma=%.6f", x[0], x[1])
        return EstimationResult(
            model="SIR",
            fitted_beta=float(x[0]),
            fitted_gamma=float(x[1]),
            fitted_sigma=None,
            mse=float(np.mean(errors ** 2)),
            mae=float(np.mean(np.abs(errors))),
            std_errors={"beta": float(se[0]), "gamma": float(se[1])},
            success=success,
            message=message,
            initial_conditions={"S0": s0, "I0": i0, "R0": r0},
        )

    def fit_seir(self, observed_i, observed_r, population):
        """Fit beta, sigma and gamma of the SEIR model to I and R observations."""
        obs_i, obs_r = _prepare_observations(observed_i, observed_r)
        pop = float(population)
        n = obs_i.size
        t = np.arange(n, dtype=float)
        i0 = max(obs_i[0], 1.0)
        r0 = max(obs_r[0], 0.0)
        e0 = 0.0
        s0 = pop - i0 - r0 - e0
        if s0 <= 0:
            raise ValueError("initial conditions leave no susceptible population")
        scale = max(float(np.max(np.abs(obs_i))), float(np.max(np.abs(obs_r))), 1.0)

        def simulate(params):
            beta, sigma, gamma = params
            return odeint(_seir_rhs, [s0, e0, i0, r0], t,
                          args=(beta, sigma, gamma, pop))

        def residuals(params):
            sol = simulate(params)
            return np.concatenate([sol[:, 2] - obs_i, sol[:, 3] - obs_r]) / scale

        x, success, message = self._solve(residuals, np.array([0.3, 0.2, 0.1]),
                                          [0.0, 0.0, 0.0], [5.0, 5.0, 5.0])
        sol = simulate(x)
        errors = np.concatenate([sol[:, 2] - obs_i, sol[:, 3] - obs_r])
        se = self._standard_errors(residuals, x)
        logger.info("SEIR fit: beta=%.6f sigma=%.6f gamma=%.6f", x[0], x[1], x[2])
        return EstimationResult(
            model="SEIR",
            fitted_beta=float(x[0]),
            fitted_gamma=float(x[2]),
            fitted_sigma=float(x[1]),
            mse=float(np.mean(errors ** 2)),
            mae=float(np.mean(np.abs(errors))),
            std_errors={"beta": float(se[0]), "sigma": float(se[1]), "gamma": float(se[2])},
            success=success,
            message=message,
            initial_conditions={"S0": s0, "E0": e0, "I0": i0, "R0": r0},
        )


def write_estimation_report(results, path):
    """Write fitted parameters with standard errors and fit errors to a text file."""
    lines = ["Parameter estimation results (Hubei COVID-19 data)", ""]
    for res in results:
        lines.append(f"Model: {res.model}")
        lines.append(f"  beta  = {res.fitted_beta:.6f} (std. error {res.std_errors.get('beta', float('nan')):.6g})")
        if res.fitted_sigma is not None:
            lines.append(f"  sigma = {res.fitted_sigma:.6f} (std. error {res.std_errors.get('sigma', float('nan')):.6g})")
        lines.append(f"  gamma = {res.fitted_gamma:.6f} (std. error {res.std_errors.get('gamma', float('nan')):.6g})")
        lines.append(f"  MSE   = {res.mse:.6g}")
        lines.append(f"  MAE   = {res.mae:.6g}")
        lines.append(f"  initial conditions = {res.initial_conditions}")
        lines.append(f"  optimizer success = {res.success} ({res.message})")
        lines.append("")
    write_lines(path, lines)
    return lines
