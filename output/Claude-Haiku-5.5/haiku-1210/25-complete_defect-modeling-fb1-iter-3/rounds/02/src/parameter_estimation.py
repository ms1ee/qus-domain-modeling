"""Parameter estimation for SI, SIR and SEIR models fitted to observed data.

Two optimisation algorithms are available: bounded least squares (trust
region reflective) and bounded Nelder-Mead (penalised). Standard errors are
obtained from the finite-difference Jacobian of the residuals.
"""

import logging
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import least_squares, minimize

from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

ESTIMATION_METHODS = ("least_squares", "nelder-mead")


@dataclass
class ParameterEstimate:
    """A fitted parameter with its standard error."""

    name: str
    fittedValue: float
    error: float
    estimationMethod: str
    model: str


@dataclass
class EstimationResult:
    """Result of fitting one model: estimates, predicted series and fit RMSE."""

    model: str
    estimates: list = field(default_factory=list)
    predictions: dict = field(default_factory=dict)
    rmse: float = float("nan")


def _check_method(method):
    if method not in ESTIMATION_METHODS:
        raise ValueError(f"unknown estimation method {method!r}; "
                         f"choose from {ESTIMATION_METHODS}")


def _optimise(residuals, x0, lower, upper, method):
    """Minimise the sum of squared residuals within bounds."""
    if method == "least_squares":
        return least_squares(residuals, x0, bounds=(lower, upper)).x

    def penalised_cost(x):
        if np.any(x < lower) or np.any(x > upper):
            return 1e12
        r = residuals(x)
        return float(r @ r)

    result = minimize(penalised_cost, x0, method="Nelder-Mead",
                      options={"maxiter": 5000, "xatol": 1e-10, "fatol": 1e-14})
    return np.clip(result.x, lower, upper)


def _standard_errors(residuals, x):
    """Standard errors from the finite-difference Jacobian at the solution."""
    base = residuals(x)
    n_par = x.size
    jac = np.empty((base.size, n_par))
    for j in range(n_par):
        step = 1e-6 * max(abs(x[j]), 1e-3)
        x_step = x.copy()
        x_step[j] += step
        jac[:, j] = (residuals(x_step) - base) / step
    dof = max(base.size - n_par, 1)
    sigma2 = float(base @ base) / dof
    try:
        cov = np.linalg.pinv(jac.T @ jac) * sigma2
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        return np.full(n_par, np.nan)


def _fit_model(label, names, x0, lower, upper, simulate, observed, method):
    """Generic fitting routine.

    simulate(x) returns a dict of model arrays; observed maps series names
    to observed arrays of the same length.
    """
    _check_method(method)
    lower = np.asarray(lower, dtype=float)
    upper = np.asarray(upper, dtype=float)
    x0 = np.clip(np.asarray(x0, dtype=float), lower, upper)
    scales = {key: max(float(np.max(np.abs(val))), 1.0) for key, val in observed.items()}

    def residuals(x):
        out = simulate(x)
        parts = [(out[key] - observed[key]) / scales[key] for key in observed]
        resid = np.concatenate(parts)
        return np.nan_to_num(resid, nan=1e6, posinf=1e6, neginf=-1e6)

    x_hat = _optimise(residuals, x0, lower, upper, method)
    errors = _standard_errors(residuals, x_hat)
    out = simulate(x_hat)
    rmse = float(np.sqrt(np.mean((out["I"] - observed["I"]) ** 2)))
    estimates = [ParameterEstimate(name, float(x_hat[i]), float(errors[i]), method, label)
                 for i, name in enumerate(names)]
    predictions = {key: np.asarray(out[key], dtype=float) for key in observed}
    logger.info("%s fit finished: %s, RMSE(I)=%.4g", label,
                ", ".join(f"{e.name}={e.fittedValue:.5g}" for e in estimates), rmse)
    return EstimationResult(label, estimates, predictions, rmse)


def _check_series(*series):
    """Validate observed series: equal length, at least two days, finite."""
    arrays = [np.asarray(s, dtype=float).ravel() for s in series]
    length = arrays[0].size
    if length < 2:
        raise ValueError("at least two observed days are required for fitting")
    for arr in arrays:
        if arr.size != length:
            raise ValueError("observed series must have equal length")
        if not np.all(np.isfinite(arr)):
            raise ValueError("observed series contain non-finite values")
    return arrays


def estimate_si_parameters(i_obs, population, r=10.0, method="least_squares"):
    """Fit the SI transmission rate beta (contact rate r fixed)."""
    (i_obs,) = _check_series(i_obs)
    i0 = float(i_obs[0])
    days = i_obs.size - 1

    def simulate(x):
        model = SIModel({"N": population, "beta": float(x[0]), "r": r,
                         "S0": population - i0, "I0": i0, "days": days, "dt": 0.5})
        return model.run_simulation()

    return _fit_model("SI", ["beta"], [0.01], [0.0], [1.0], simulate,
                      {"I": i_obs}, method)


def estimate_sir_parameters(i_obs, r_obs, population, method="least_squares"):
    """Fit the SIR parameters beta and gamma to active cases and removals."""
    i_obs, r_obs = _check_series(i_obs, r_obs)
    i0 = float(i_obs[0])
    r0 = float(r_obs[0])
    days = i_obs.size - 1

    def simulate(x):
        model = SIRModel({"N": population, "beta": float(x[0]), "gamma": float(x[1]),
                          "S0": population - i0 - r0, "I0": i0, "R0": r0,
                          "days": days, "dt": 0.5})
        return model.run_simulation()

    return _fit_model("SIR", ["beta", "gamma"], [0.3, 0.1], [0.0, 1e-4], [5.0, 5.0],
                      simulate, {"I": i_obs, "R": r_obs}, method)


def estimate_seir_parameters(e_obs, i_obs, r_obs, population, method="least_squares"):
    """Fit the SEIR parameters beta, sigma and gamma.

    The initial exposed count is taken from the first observed exposed value.
    """
    e_obs, i_obs, r_obs = _check_series(e_obs, i_obs, r_obs)
    e0 = float(e_obs[0])
    i0 = float(i_obs[0])
    r0 = float(r_obs[0])
    days = i_obs.size - 1

    def simulate(x):
        model = SEIRModel({"N": population, "beta": float(x[0]), "sigma": float(x[1]),
                           "gamma": float(x[2]), "S0": population - e0 - i0 - r0,
                           "E0": e0, "I0": i0, "R0": r0, "days": days, "dt": 0.5})
        return model.run_simulation()

    return _fit_model("SEIR", ["beta", "sigma", "gamma"], [0.3, 0.2, 0.1],
                      [0.0, 1e-3, 1e-4], [5.0, 2.0, 5.0], simulate,
                      {"I": i_obs, "R": r_obs}, method)
