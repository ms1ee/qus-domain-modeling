"""Parameter estimation for the SIR and SEIR models fitted to processed COVID-19 data."""

import logging
import math
from dataclasses import dataclass, field

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares, minimize

from models.numerics import require_positive_finite
from report import write_lines

logger = logging.getLogger(__name__)

SUPPORTED_ALGORITHMS = ("least_squares", "nelder-mead")
PARAMETER_NAMES = {"SIR": ["beta", "gamma"], "SEIR": ["beta", "sigma", "gamma"]}
INITIAL_GUESS = {"SIR": [0.3, 0.1], "SEIR": [0.3, 0.2, 0.1]}
BOUNDS = {"beta": (1e-4, 3.0), "sigma": (1e-3, 3.0), "gamma": (1e-4, 3.0)}
PENALTY = 1e3


@dataclass
class EstimationResult:
    """One fitted parameter with its standard error."""

    parameterName: str
    fittedValue: float
    standardError: float


@dataclass
class FitResult:
    """Outcome of one parameter estimation run."""

    model: str
    algorithm: str
    estimates: list = field(default_factory=list)
    rmse: float = float("nan")
    r_squared: float = float("nan")
    rss: float = float("nan")
    n_observations: int = 0
    population: float = float("nan")
    success: bool = False
    message: str = ""

    def parameter_dict(self):
        """Return {parameter name: fitted value}."""
        return {item.parameterName: item.fittedValue for item in self.estimates}


def _observed_series(model, daily):
    """Observed series used in the least-squares residuals."""
    if model == "SIR":
        return {"I": daily["I"].to_numpy(float), "R": daily["R"].to_numpy(float)}
    return {
        "E": daily["E"].to_numpy(float),
        "I": daily["I"].to_numpy(float),
        "R": daily["R"].to_numpy(float),
    }


def _initial_state(model, daily, population):
    """Initial compartments taken from the first day of data."""
    first = daily.iloc[0]
    i0 = max(float(first["I"]), 1.0)
    r0 = max(float(first["R"]), 0.0)
    if model == "SIR":
        return np.array([population - i0 - r0, i0, r0])
    e0 = max(float(first["E"]), 0.0)
    return np.array([population - e0 - i0 - r0, e0, i0, r0])


def _make_rhs(model, theta, population):
    """Build the ODE right-hand side for the given parameter vector."""
    if model == "SIR":
        beta, gamma = theta

        def rhs(_t, y):
            s, i, _r = y
            infection = beta * s * i / population
            return np.array([-infection, infection - gamma * i, gamma * i])
    else:
        beta, sigma, gamma = theta

        def rhs(_t, y):
            s, e, i, _r = y
            infection = beta * s * i / population
            return np.array([-infection, infection - sigma * e,
                             sigma * e - gamma * i, gamma * i])
    return rhs


def _predict_full(model, theta, daily, population):
    """Simulate the model over the observation days; None if the solver fails."""
    t_eval = np.arange(len(daily), dtype=float)
    y0 = _initial_state(model, daily, population)
    try:
        sol = solve_ivp(_make_rhs(model, theta, population), (0.0, t_eval[-1]), y0,
                        t_eval=t_eval, method="LSODA", rtol=1e-6, atol=1e-6)
    except Exception:  # solver errors are treated as failed predictions
        return None
    if not sol.success or sol.y.shape[1] != t_eval.size or not np.all(np.isfinite(sol.y)):
        return None
    if model == "SIR":
        return {"S": sol.y[0], "I": sol.y[1], "R": sol.y[2]}
    return {"S": sol.y[0], "E": sol.y[1], "I": sol.y[2], "R": sol.y[3]}


def _residual_vector(model, theta, daily, population, observed):
    """Residuals scaled per series so that each series has comparable weight."""
    pred = _predict_full(model, theta, daily, population)
    n_total = len(observed) * len(daily)
    if pred is None:
        return np.full(n_total, PENALTY)
    parts = []
    for name, obs in observed.items():
        scale = max(float(np.max(np.abs(obs))), 1.0)
        parts.append((pred[name] - obs) / scale)
    return np.concatenate(parts)


def _numerical_jacobian(func, theta, rel_step=1e-4):
    """Central-difference Jacobian of a residual function."""
    base = func(theta)
    jac = np.empty((base.size, theta.size))
    for j in range(theta.size):
        h = rel_step * max(abs(theta[j]), 1e-3)
        upper = theta.copy()
        lower = theta.copy()
        upper[j] += h
        lower[j] -= h
        jac[:, j] = (func(upper) - func(lower)) / (2.0 * h)
    return jac


def _standard_errors(jac, rss, m, p):
    """Standard errors from the approximate covariance sigma^2 (J^T J)^-1."""
    dof = m - p
    if dof <= 0:
        return np.full(p, np.nan)
    sigma2 = rss / dof
    cov = np.linalg.pinv(jac.T @ jac) * sigma2
    return np.sqrt(np.maximum(np.diag(cov), 0.0))


class ParameterEstimator:
    """Fits SIR or SEIR parameters to daily S/E/I/R data.

    algorithm: "least_squares" (trust-region reflective) or "nelder-mead".
    """

    def __init__(self, algorithm="least_squares", tolerance=1e-8, maxIterations=500):
        if algorithm not in SUPPORTED_ALGORITHMS:
            raise ValueError(f"algorithm must be one of {SUPPORTED_ALGORITHMS}")
        self.algorithm = algorithm
        self.tolerance = require_positive_finite("tolerance", tolerance)
        if int(maxIterations) < 1:
            raise ValueError("maxIterations must be at least 1")
        self.maxIterations = int(maxIterations)

    def fit(self, model, daily, population):
        """Estimate parameters; returns a FitResult (never raises for fit failures)."""
        model_key = str(model).upper()
        if model_key not in PARAMETER_NAMES:
            raise ValueError(f"unknown model {model!r}")
        population = require_positive_finite("population", population)
        if len(daily) < 3:
            raise ValueError("at least three observations are required for fitting")

        names = PARAMETER_NAMES[model_key]
        observed = _observed_series(model_key, daily)
        n_obs = len(daily) * len(observed)
        lower = np.array([BOUNDS[n][0] for n in names])
        upper = np.array([BOUNDS[n][1] for n in names])
        x0 = np.array(INITIAL_GUESS[model_key], dtype=float)

        def residuals(theta):
            return _residual_vector(model_key, theta, daily, population, observed)

        try:
            if self.algorithm == "least_squares":
                opt = least_squares(
                    residuals, x0, bounds=(lower, upper),
                    xtol=self.tolerance, ftol=self.tolerance, gtol=self.tolerance,
                    max_nfev=self.maxIterations,
                )
            else:
                opt = minimize(
                    lambda th: float(np.sum(residuals(th) ** 2)), x0,
                    method="Nelder-Mead", bounds=list(zip(lower, upper)),
                    options={"xatol": self.tolerance, "fatol": self.tolerance,
                             "maxiter": self.maxIterations,
                             "maxfev": 2 * self.maxIterations},
                )
            theta = np.clip(np.asarray(opt.x, dtype=float), lower, upper)
            converged = bool(opt.success)
            message = str(opt.message)

            res_vec = residuals(theta)
            rss = float(np.sum(res_vec ** 2))
            jac = _numerical_jacobian(residuals, theta)
            errors = _standard_errors(jac, rss, res_vec.size, theta.size)

            pred = _predict_full(model_key, theta, daily, population)
            y_obs = daily["I"].to_numpy(float)
            if pred is None:
                rmse, r2 = float("nan"), float("nan")
            else:
                err = pred["I"] - y_obs
                rmse = float(np.sqrt(np.mean(err ** 2)))
                ss_tot = float(np.sum((y_obs - y_obs.mean()) ** 2))
                r2 = 1.0 - float(np.sum(err ** 2)) / ss_tot if ss_tot > 0 else float("nan")
        except Exception as exc:  # estimation problems are reported, not raised
            logger.error("Parameter estimation (%s, %s) failed: %s",
                         model_key, self.algorithm, exc)
            return FitResult(
                model=model_key, algorithm=self.algorithm,
                estimates=[EstimationResult(n, float("nan"), float("nan")) for n in names],
                n_observations=n_obs, population=population, success=False,
                message=str(exc),
            )

        estimates = [EstimationResult(name, float(theta[k]), float(errors[k]))
                     for k, name in enumerate(names)]
        logger.info("%s fitted with %s: %s", model_key, self.algorithm,
                    ", ".join(f"{e.parameterName}={e.fittedValue:.5f}" for e in estimates))
        return FitResult(
            model=model_key, algorithm=self.algorithm, estimates=estimates,
            rmse=rmse, r_squared=r2, rss=rss, n_observations=n_obs,
            population=population, success=converged, message=message,
        )


def simulate_fitted_model(fit, daily):
    """Simulate a fitted model over the observation days.

    Returns a dict of arrays (keys S, I, R and E for SEIR) or None if the
    solver fails.
    """
    theta = np.array([fit.parameter_dict()[name] for name in PARAMETER_NAMES[fit.model]])
    return _predict_full(fit.model, theta, daily, fit.population)


def write_estimation_report(fits, path):
    """Write fitted values, standard errors and fit statistics to a text file."""
    lines = ["Parameter estimation results", "=" * 64, ""]
    for fit in fits:
        lines.append(f"Model: {fit.model} | algorithm: {fit.algorithm} | "
                     f"converged: {fit.success}")
        if fit.message:
            lines.append(f"Solver message: {fit.message}")
        lines.append(f"{'Parameter':<12}{'Fitted value':>18}{'Std. error':>18}")
        for item in fit.estimates:
            lines.append(f"{item.parameterName:<12}{item.fittedValue:>18.6f}"
                         f"{item.standardError:>18.6f}")
        if fit.model == "SIR" and all(math.isfinite(e.fittedValue) for e in fit.estimates):
            beta = fit.parameter_dict()["beta"]
            gamma = fit.parameter_dict()["gamma"]
            lines.append(f"Derived R0 = beta / gamma = {beta / gamma:.4f}")
        lines.append(f"RMSE (active infected I): {fit.rmse:.4f}")
        lines.append(f"R^2 (active infected I): {fit.r_squared:.4f}")
        lines.append(f"Residual sum of squares (scaled): {fit.rss:.6g}")
        lines.append(f"Number of observations: {fit.n_observations}")
        lines.append("")
    write_lines(path, lines)
    logger.info("Parameter estimation report written to %s", path)
    return path
