"""Parameter estimation for the SI, SIR and SEIR models fitted to observed data.

Fits use bounded nonlinear least squares (scipy.optimize.least_squares). Residuals
are scaled by the maximum observed magnitude of each series. Standard errors come
from the Gauss-Newton covariance estimate built from the final Jacobian.
"""

import logging

import numpy as np
from scipy.optimize import least_squares

from config import DEFAULT_SEIR_CONFIG
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

FIT_DT = 0.25
PENALTY = 1e3


def _scaled_residuals(simulated, observed):
    """Return (simulated - observed) divided by the scale of the observations."""
    scale = max(float(np.max(np.abs(observed))), 1.0)
    return (np.asarray(simulated, dtype=float) - np.asarray(observed, dtype=float)) / scale


def _fit(param_names, initial, lower, upper, simulate, observations):
    """Run a bounded least-squares fit.

    Args:
        param_names: ordered parameter names.
        initial, lower, upper: starting values and bounds.
        simulate: callable mapping a parameter dict to a dict of simulated series.
        observations: list of (series_key, observed_array) pairs.

    Returns:
        dict with keys params, std_errors, sse, rmse, converged, message,
        fitted_series.
    """
    n_res = sum(len(obs) for _, obs in observations)

    def residuals(vector):
        params = dict(zip(param_names, vector))
        try:
            simulated = simulate(params)
            parts = [_scaled_residuals(simulated[key], obs) for key, obs in observations]
            res = np.concatenate(parts)
        except (ValueError, FloatingPointError):
            return np.full(n_res, PENALTY)
        return np.nan_to_num(res, nan=PENALTY, posinf=PENALTY, neginf=-PENALTY)

    solution = least_squares(
        residuals,
        np.asarray(initial, dtype=float),
        bounds=(np.asarray(lower, dtype=float), np.asarray(upper, dtype=float)),
    )
    params = dict(zip(param_names, solution.x.tolist()))
    dof = max(n_res - len(param_names), 1)
    sse = float(np.sum(solution.fun ** 2))
    sigma2 = sse / dof
    try:
        covariance = np.linalg.pinv(solution.jac.T @ solution.jac) * sigma2
        errors = np.sqrt(np.clip(np.diag(covariance), 0.0, None))
    except np.linalg.LinAlgError:
        errors = np.full(len(param_names), np.nan)
    fitted = simulate(params)
    rmse = {
        key: float(np.sqrt(np.mean((np.asarray(fitted[key]) - obs) ** 2)))
        for key, obs in observations
    }
    if not solution.success:
        logger.warning("Fit did not report convergence: %s", solution.message)
    return {
        "params": params,
        "std_errors": dict(zip(param_names, errors.tolist())),
        "sse": sse,
        "rmse": rmse,
        "converged": bool(solution.success),
        "message": str(solution.message),
        "fitted_series": fitted,
    }


def _validate_data(data):
    """Check that the data dictionary has a usable observed series."""
    if "N" not in data or "I" not in data or "R" not in data:
        raise ValueError("data must contain N, I and R")
    observed_i = np.asarray(data["I"], dtype=float)
    observed_r = np.asarray(data["R"], dtype=float)
    if observed_i.size < 3 or observed_i.size != observed_r.size:
        raise ValueError("I and R series must have equal length of at least 3")
    return float(data["N"]), observed_i, observed_r


def fit_si(data):
    """Estimate the effective contact rate beta of the SI model from the I series."""
    population, observed_i, _ = _validate_data(data)
    days = observed_i.size - 1
    i0 = max(float(observed_i[0]), 1.0)

    def simulate(params):
        model = SIModel(
            {
                "N": population,
                "beta": params["beta"],
                "r": 1.0,
                "S0": population - i0,
                "I0": i0,
                "days": days,
                "dt": FIT_DT,
            }
        )
        return {"I": model.run_simulation()["I"]}

    fit = _fit(["beta"], [0.3], [1e-9], [1.0], simulate, [("I", observed_i)])
    fit["basic_reproduction_number"] = fit["params"]["beta"]
    fit["fixed"] = {"r": 1.0}
    return fit


def fit_sir(data):
    """Estimate beta and gamma of the SIR model from the I and R series."""
    population, observed_i, observed_r = _validate_data(data)
    days = observed_i.size - 1
    i0 = max(float(observed_i[0]), 1.0)
    r_init = max(float(observed_r[0]), 0.0)
    s0 = population - i0 - r_init

    def simulate(params):
        model = SIRModel(
            {
                "N": population,
                "beta": params["beta"],
                "gamma": params["gamma"],
                "S0": s0,
                "I0": i0,
                "R0": r_init,
                "days": days,
                "dt": FIT_DT,
            }
        )
        output = model.run_simulation()
        return {"I": output["I"], "R": output["R"]}

    fit = _fit(
        ["beta", "gamma"],
        [0.3, 0.1],
        [1e-9, 1e-9],
        [1.0, 1.0],
        simulate,
        [("I", observed_i), ("R", observed_r)],
    )
    fit["basic_reproduction_number"] = fit["params"]["beta"] / fit["params"]["gamma"]
    fit["fixed"] = {}
    return fit


def fit_seir(data):
    """Estimate beta, sigma and gamma of the SEIR model (contact rate r fixed)."""
    population, observed_i, observed_r = _validate_data(data)
    days = observed_i.size - 1
    e_series = data.get("E")
    e0 = max(float(np.asarray(e_series, dtype=float)[0]), 0.0) if e_series is not None else 0.0
    i0 = max(float(observed_i[0]), 1.0)
    r_init = max(float(observed_r[0]), 0.0)
    s0 = population - e0 - i0 - r_init
    contact_rate = float(DEFAULT_SEIR_CONFIG["r"])

    def simulate(params):
        model = SEIRModel(
            {
                "N": population,
                "beta": params["beta"],
                "sigma": params["sigma"],
                "gamma": params["gamma"],
                "r": contact_rate,
                "S0": s0,
                "E0": e0,
                "I0": i0,
                "R0": r_init,
                "days": days,
                "dt": FIT_DT,
            }
        )
        output = model.run_simulation()
        return {"I": output["I"], "R": output["R"]}

    fit = _fit(
        ["beta", "sigma", "gamma"],
        [0.03, 0.1, 0.1],
        [1e-9, 1e-3, 1e-3],
        [1.0, 2.0, 2.0],
        simulate,
        [("I", observed_i), ("R", observed_r)],
    )
    params = fit["params"]
    fit["basic_reproduction_number"] = (
        params["beta"] * contact_rate / params["gamma"]
    )
    fit["fixed"] = {"r": contact_rate}
    return fit
