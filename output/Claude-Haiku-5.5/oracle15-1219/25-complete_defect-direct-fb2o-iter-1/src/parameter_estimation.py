"""Least-squares parameter estimation for the SI, SIR and SEIR models.

Each model is fitted to the Hubei cumulative confirmed cases (SI) or to the
active infectious (I) and removed (R) counts (SIR, SEIR). Residuals are
normalised per variable, and parameter standard errors are approximated from
the Jacobian at the optimum.
"""

import logging

import numpy as np
from scipy.optimize import least_squares

from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

SI_R_DEFAULT = 10.0


def initial_conditions(processed, population):
    """Return the initial compartments ``(S0, E0, I0, R0)`` from the data.

    The initial infectious count is floored at 1 so that the epidemic can start.
    """
    row = processed.iloc[0]
    e0 = float(row["E"])
    i0 = max(float(row["I"]), 1.0)
    r0 = float(row["R"])
    s0 = population - e0 - i0 - r0
    if s0 < 0:
        raise ValueError("initial state exceeds the population")
    return s0, e0, i0, r0


def _simulate_si(params, population, i0, days, r):
    """Run the SI model with ``beta = params[0]``."""
    model = SIModel(
        {
            "N": population,
            "beta": float(params[0]),
            "r": r,
            "S0": population - i0,
            "I0": i0,
            "days": days,
            "dt": 1.0,
        }
    )
    out = model.run_simulation()
    susceptible = out["S"]
    return {
        "S": susceptible,
        "I": out["I"],
        "R": np.zeros_like(susceptible),
        "C": population - susceptible,
    }


def _simulate_sir(params, population, init, days):
    """Run the SIR model with ``beta, gamma = params``."""
    s0, _, i0, r0 = init
    model = SIRModel(
        {
            "N": population,
            "beta": float(params[0]),
            "gamma": float(params[1]),
            "S0": s0,
            "I0": i0,
            "R0": r0,
            "days": days,
            "dt": 1.0,
        }
    )
    out = model.run_simulation()
    return {
        "S": out["S"],
        "I": out["I"],
        "R": out["R"],
        "C": population - out["S"],
    }


def _simulate_seir(params, population, init, days):
    """Run the SEIR model with ``beta, sigma, gamma = params``."""
    s0, e0, i0, r0 = init
    model = SEIRModel(
        {
            "N": population,
            "beta": float(params[0]),
            "sigma": float(params[1]),
            "gamma": float(params[2]),
            "S0": s0,
            "E0": e0,
            "I0": i0,
            "R0": r0,
            "days": days,
            "dt": 1.0,
        }
    )
    out = model.run_simulation()
    return {
        "S": out["S"],
        "E": out["E"],
        "I": out["I"],
        "R": out["R"],
        "C": population - out["S"],
    }


def _fit_model(model_name, simulate, observed, x0, lower, upper, names):
    """Fit parameters by bounded least squares and summarise the result.

    Parameters
    ----------
    model_name : str
        Label used in the result dictionary.
    simulate : callable
        ``simulate(params) -> dict`` with arrays keyed like ``observed``.
    observed : dict[str, numpy.ndarray]
        Observed series, all of length ``days + 1``.
    x0, lower, upper : sequence of float
        Initial guess and bounds.
    names : sequence of str
        Parameter names.
    """
    names = list(names)
    keys = list(observed.keys())
    scales = {k: max(float(np.max(np.abs(observed[k]))), 1.0) for k in keys}
    n_res = sum(observed[k].size for k in keys)

    def residuals(params):
        try:
            sim = simulate(params)
            return np.concatenate(
                [(np.asarray(sim[k], float) - observed[k]) / scales[k] for k in keys]
            )
        except (ValueError, FloatingPointError, ZeroDivisionError, OverflowError):
            return np.full(n_res, 1e3)

    fit = least_squares(
        residuals,
        np.asarray(x0, float),
        bounds=(np.asarray(lower, float), np.asarray(upper, float)),
        method="trf",
        x_scale="jac",
    )
    params = fit.x
    sim = {k: np.asarray(v, float) for k, v in simulate(params).items()}

    rmse, mae = {}, {}
    for k in keys:
        err = sim[k] - observed[k]
        rmse[k] = float(np.sqrt(np.mean(err ** 2)))
        mae[k] = float(np.mean(np.abs(err)))

    dof = max(n_res - len(params), 1)
    s2 = 2.0 * fit.cost / dof
    try:
        cov = np.linalg.pinv(fit.jac.T @ fit.jac) * s2
        std_errors = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except (np.linalg.LinAlgError, ValueError):
        std_errors = np.full(len(params), np.nan)

    return {
        "model": model_name,
        "parameters": {n: float(v) for n, v in zip(names, params)},
        "std_errors": {n: float(v) for n, v in zip(names, std_errors)},
        "initial_guess": {n: float(v) for n, v in zip(names, x0)},
        "rmse": rmse,
        "mae": mae,
        "cost": float(fit.cost),
        "success": bool(fit.success),
        "message": str(fit.message),
        "simulation": sim,
        "observed": observed,
    }


def _check_length(processed):
    """Ensure there are enough data points to fit a model."""
    if len(processed) < 3:
        raise ValueError("at least three data points are required for fitting")
    return len(processed) - 1


def estimate_si(processed, population, r=SI_R_DEFAULT):
    """Estimate ``beta`` of the SI model from cumulative confirmed cases."""
    days = _check_length(processed)
    observed_c = processed["cumulative_confirmed"].to_numpy(float)
    i0 = max(float(observed_c[0]), 1.0)

    def simulate(params):
        return _simulate_si(params, population, i0, days, r)

    return _fit_model(
        "SI",
        simulate,
        {"C": observed_c},
        x0=[0.02],
        lower=[1e-6],
        upper=[1.0],
        names=["beta"],
    )


def estimate_sir(processed, population):
    """Estimate ``beta`` and ``gamma`` of the SIR model."""
    days = _check_length(processed)
    init = initial_conditions(processed, population)
    observed = {
        "I": processed["I"].to_numpy(float),
        "R": processed["R"].to_numpy(float),
    }

    def simulate(params):
        return _simulate_sir(params, population, init, days)

    return _fit_model(
        "SIR",
        simulate,
        observed,
        x0=[0.3, 0.1],
        lower=[1e-4, 1e-3],
        upper=[5.0, 2.0],
        names=["beta", "gamma"],
    )


def estimate_seir(processed, population):
    """Estimate ``beta``, ``sigma`` and ``gamma`` of the SEIR model."""
    days = _check_length(processed)
    init = initial_conditions(processed, population)
    observed = {
        "I": processed["I"].to_numpy(float),
        "R": processed["R"].to_numpy(float),
    }

    def simulate(params):
        return _simulate_seir(params, population, init, days)

    return _fit_model(
        "SEIR",
        simulate,
        observed,
        x0=[0.4, 0.2, 0.1],
        lower=[1e-4, 0.01, 1e-3],
        upper=[5.0, 1.0, 2.0],
        names=["beta", "sigma", "gamma"],
    )


def estimate_all(processed, population, si_r=SI_R_DEFAULT):
    """Fit SI, SIR and SEIR models; a failed fit is logged and skipped.

    Returns
    -------
    dict
        Mapping from model name (``"SI"``, ``"SIR"``, ``"SEIR"``) to the fit
        result dictionary.
    """
    results = {}
    estimators = (
        ("SI", lambda: estimate_si(processed, population, r=si_r)),
        ("SIR", lambda: estimate_sir(processed, population)),
        ("SEIR", lambda: estimate_seir(processed, population)),
    )
    for name, run in estimators:
        try:
            results[name] = run()
            logger.info(
                "%s fit: %s", name,
                ", ".join(f"{k}={v:.5g}" for k, v in results[name]["parameters"].items()),
            )
        except Exception:  # keep going if one model cannot be fitted
            logger.exception("Parameter estimation failed for %s", name)
    return results
