"""Parameter estimation for the SI, SIR and SEIR models against daily data."""

import logging
from typing import Dict, Optional

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from utils import write_text

LOGGER = logging.getLogger("epidemic")
PARAM_LOWER = 1e-6
PARAM_UPPER = 10.0


def _observed(daily: pd.DataFrame, column: str) -> np.ndarray:
    """Return a column of the daily frame as a float array."""
    if column not in daily.columns:
        raise ValueError(f"daily data has no column '{column}'")
    return daily[column].to_numpy(dtype=float)


def _scaled(pred: np.ndarray, obs: np.ndarray) -> np.ndarray:
    """Residuals scaled by the magnitude of the observations."""
    scale = max(1.0, float(np.max(np.abs(obs))))
    return (pred - obs) / scale


def _standard_errors(result, n_params: int) -> np.ndarray:
    """Approximate standard errors from the Jacobian at the optimum."""
    jac = result.jac
    residuals = result.fun
    dof = max(1, residuals.size - n_params)
    s2 = float(np.sum(residuals ** 2)) / dof
    try:
        cov = np.linalg.pinv(jac.T @ jac) * s2
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except (np.linalg.LinAlgError, ValueError):
        return np.full(n_params, np.nan)


def _package(name, names, values, se, result, rmse_i, rmse_r, r0) -> dict:
    return {
        "model": name,
        "parameters": dict(zip(names, [float(v) for v in values])),
        "standard_errors": dict(zip(names, [float(v) for v in se])),
        "rmse": {"I": rmse_i, "R": rmse_r},
        "R0": r0,
        "cost": float(result.cost),
        "success": bool(result.success),
        "message": str(result.message),
    }


def fit_si(daily: pd.DataFrame, population: float) -> dict:
    """Fit the effective SI rate (beta * r) to the active-case series I."""
    i_obs = _observed(daily, "I")
    days = len(i_obs) - 1
    i0 = float(i_obs[0])

    def simulate(params):
        return SIModel({"N": population, "beta": float(params[0]), "r": 1.0,
                        "S0": population - i0, "I0": i0, "days": days,
                        "dt": 1.0}).run_simulation()

    def residuals(params):
        return _scaled(simulate(params)["I"][1:], i_obs[1:])

    result = least_squares(residuals, x0=[0.3], bounds=([PARAM_LOWER], [PARAM_UPPER]))
    se = _standard_errors(result, 1)
    pred = simulate(result.x)["I"]
    rmse_i = float(np.sqrt(np.mean((pred[1:] - i_obs[1:]) ** 2)))
    return _package("SI", ["beta_eff"], result.x, se, result, rmse_i, None, None)


def fit_sir(daily: pd.DataFrame, population: float) -> dict:
    """Fit beta and gamma of the SIR model to I and R."""
    i_obs = _observed(daily, "I")
    r_obs = _observed(daily, "R")
    days = len(i_obs) - 1
    i0, r0 = float(i_obs[0]), float(r_obs[0])
    s0 = population - i0 - r0

    def simulate(params):
        return SIRModel({"N": population, "beta": float(params[0]),
                         "gamma": float(params[1]), "S0": s0, "I0": i0,
                         "R0": r0, "days": days, "dt": 1.0}).run_simulation()

    def residuals(params):
        pred = simulate(params)
        return np.concatenate([_scaled(pred["I"][1:], i_obs[1:]),
                               _scaled(pred["R"][1:], r_obs[1:])])

    result = least_squares(residuals, x0=[0.3, 0.1],
                           bounds=([PARAM_LOWER] * 2, [PARAM_UPPER] * 2))
    se = _standard_errors(result, 2)
    pred = simulate(result.x)
    rmse_i = float(np.sqrt(np.mean((pred["I"][1:] - i_obs[1:]) ** 2)))
    rmse_r = float(np.sqrt(np.mean((pred["R"][1:] - r_obs[1:]) ** 2)))
    r_number = float(result.x[0] / result.x[1])
    return _package("SIR", ["beta", "gamma"], result.x, se, result,
                    rmse_i, rmse_r, r_number)


def fit_seir(daily: pd.DataFrame, population: float) -> dict:
    """Fit the effective transmission rate, sigma and gamma of SEIR to I and R."""
    i_obs = _observed(daily, "I")
    r_obs = _observed(daily, "R")
    e_obs = _observed(daily, "E")
    days = len(i_obs) - 1
    e0, i0, r0 = float(e_obs[0]), float(i_obs[0]), float(r_obs[0])
    s0 = population - e0 - i0 - r0

    def simulate(params):
        return SEIRModel({"N": population, "beta": float(params[0]),
                          "sigma": float(params[1]), "gamma": float(params[2]),
                          "r": 1.0, "S0": s0, "E0": e0, "I0": i0, "R0": r0,
                          "days": days, "dt": 1.0}).run_simulation()

    def residuals(params):
        pred = simulate(params)
        return np.concatenate([_scaled(pred["I"][1:], i_obs[1:]),
                               _scaled(pred["R"][1:], r_obs[1:])])

    result = least_squares(residuals, x0=[0.3, 0.2, 0.1],
                           bounds=([PARAM_LOWER] * 3, [PARAM_UPPER] * 3))
    se = _standard_errors(result, 3)
    pred = simulate(result.x)
    rmse_i = float(np.sqrt(np.mean((pred["I"][1:] - i_obs[1:]) ** 2)))
    rmse_r = float(np.sqrt(np.mean((pred["R"][1:] - r_obs[1:]) ** 2)))
    r_number = float(result.x[0] / result.x[2])
    return _package("SEIR", ["beta_eff", "sigma", "gamma"], result.x, se, result,
                    rmse_i, rmse_r, r_number)


def estimate_all(daily: pd.DataFrame, population: float) -> Dict[str, Optional[dict]]:
    """Run all three estimations. A failed model is stored as None."""
    estimates: Dict[str, Optional[dict]] = {}
    fitters = {"SI": fit_si, "SIR": fit_sir, "SEIR": fit_seir}
    for name, fitter in fitters.items():
        try:
            estimates[name] = fitter(daily, population)
            LOGGER.info("%s estimation finished: %s", name, estimates[name]["parameters"])
        except (ValueError, FloatingPointError, np.linalg.LinAlgError) as exc:
            LOGGER.error("%s estimation failed: %s", name, exc)
            estimates[name] = None
    return estimates


def write_parameter_estimation(estimates: Dict[str, Optional[dict]], path,
                               n_days: int) -> None:
    """Write fitted parameters, standard errors and errors to a text file."""
    lines = ["Parameter estimation results",
             f"Data: {n_days} daily observations (Hubei Province COVID-19)",
             ""]
    for name in ("SI", "SIR", "SEIR"):
        est = estimates.get(name)
        if est is None:
            lines.append(f"[{name}] estimation failed")
            lines.append("")
            continue
        lines.append(f"[{name}]")
        for param, value in est["parameters"].items():
            se = est["standard_errors"][param]
            lines.append(f"  {param} = {value:.6g} (standard error {se:.3g})")
        if est["R0"] is not None:
            lines.append(f"  R0 = beta/gamma = {est['R0']:.4f}")
        lines.append(f"  RMSE I = {est['rmse']['I']:.4f}")
        if est["rmse"]["R"] is not None:
            lines.append(f"  RMSE R = {est['rmse']['R']:.4f}")
        lines.append(f"  least-squares cost = {est['cost']:.6g}")
        lines.append(f"  optimizer success = {est['success']} ({est['message']})")
        lines.append("")
    write_text(path, "\n".join(lines))
