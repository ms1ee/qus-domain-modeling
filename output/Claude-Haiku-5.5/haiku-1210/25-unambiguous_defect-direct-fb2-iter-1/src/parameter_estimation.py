"""Nonlinear least-squares parameter estimation for SI, SIR and SEIR models."""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

from config import write_text_file
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from validation import check_positive

logger = logging.getLogger(__name__)


def _series(data, column: str) -> np.ndarray:
    if isinstance(data, pd.DataFrame):
        if column not in data.columns:
            raise ValueError(f"data has no column '{column}'")
        return data[column].to_numpy(dtype=float)
    raise ValueError("data must be a pandas DataFrame")


def _rmse(a, b) -> float:
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    return float(np.sqrt(np.mean((a - b) ** 2)))


def _standard_errors(result) -> np.ndarray:
    """Approximate standard errors from the Jacobian at the solution."""
    dof = max(result.fun.size - result.x.size, 1)
    s2 = float(np.sum(result.fun ** 2)) / dof
    try:
        cov = np.linalg.pinv(result.jac.T @ result.jac) * s2
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        return np.full(result.x.size, np.nan)


def _fit(residual_fn, x0, lower, upper):
    result = least_squares(residual_fn, x0, bounds=(lower, upper),
                           x_scale="jac", max_nfev=2000)
    return result, _standard_errors(result)


def _package(name, param_names, result, std, predicted, observed, r0=None) -> dict:
    estimate = {
        "model": name,
        "parameters": {k: float(v) for k, v in zip(param_names, result.x)},
        "std_errors": {k: float(v) for k, v in zip(param_names, std)},
        "success": bool(result.success),
        "message": str(result.message),
        "cost": float(result.cost),
        "predicted": predicted,
        "observed": observed,
        "rmse": {k: _rmse(predicted[k], observed[k]) for k in predicted},
    }
    if r0 is not None:
        estimate["R0"] = float(r0)
    return estimate


def estimate_si(data: pd.DataFrame, population: float) -> dict:
    """Fit the effective infection rate k = beta * r of the SI model to active cases I."""
    N = check_positive("population", population)
    i_obs = _series(data, "I")
    n = len(i_obs)
    if n < 2:
        raise ValueError("at least two observations are required")
    i0 = max(float(i_obs[0]), 1.0)
    s0 = N - i0

    def residuals(p):
        sim = SIModel({"N": N, "beta": p[0], "r": 1.0, "S0": s0, "I0": i0,
                       "days": n - 1, "dt": 1.0}).run_simulation()
        return sim["I"] - i_obs

    result, std = _fit(residuals, [0.1], [0.0], [10.0])
    sim = SIModel({"N": N, "beta": result.x[0], "r": 1.0, "S0": s0, "I0": i0,
                   "days": n - 1, "dt": 1.0}).run_simulation()
    return _package("SI", ["beta_eff"], result, std,
                    {"I": sim["I"]}, {"I": i_obs})


def estimate_sir(data: pd.DataFrame, population: float) -> dict:
    """Fit beta and gamma of the SIR model to active cases I and removed R."""
    N = check_positive("population", population)
    i_obs = _series(data, "I")
    r_obs = _series(data, "R")
    n = len(i_obs)
    if n < 2:
        raise ValueError("at least two observations are required")
    i0 = max(float(i_obs[0]), 1.0)
    r0 = max(float(r_obs[0]), 0.0)
    s0 = N - i0 - r0

    def make(p):
        return SIRModel({"N": N, "beta": p[0], "gamma": p[1], "S0": s0,
                         "I0": i0, "R0": r0, "days": n - 1, "dt": 1.0})

    def residuals(p):
        sim = make(p).run_simulation()
        return np.concatenate([sim["I"] - i_obs, sim["R"] - r_obs])

    result, std = _fit(residuals, [0.3, 0.1], [0.0, 1e-4], [5.0, 5.0])
    sim = make(result.x).run_simulation()
    return _package("SIR", ["beta", "gamma"], result, std,
                    {"I": sim["I"], "R": sim["R"]}, {"I": i_obs, "R": r_obs},
                    r0=result.x[0] / result.x[1])


def estimate_seir(data: pd.DataFrame, population: float) -> dict:
    """Fit beta, sigma and gamma (r fixed to 1, so beta is effective) to I and R."""
    N = check_positive("population", population)
    i_obs = _series(data, "I")
    r_obs = _series(data, "R")
    e_obs = _series(data, "E")
    n = len(i_obs)
    if n < 2:
        raise ValueError("at least two observations are required")
    e0 = max(float(e_obs[0]), 0.0)
    i0 = max(float(i_obs[0]), 1.0)
    r0 = max(float(r_obs[0]), 0.0)
    s0 = N - e0 - i0 - r0

    def make(p):
        return SEIRModel({"N": N, "beta": p[0], "sigma": p[1], "gamma": p[2],
                          "r": 1.0, "S0": s0, "E0": e0, "I0": i0, "R0": r0,
                          "days": n - 1, "dt": 1.0})

    def residuals(p):
        sim = make(p).run_simulation()
        return np.concatenate([sim["I"] - i_obs, sim["R"] - r_obs])

    result, std = _fit(residuals, [0.3, 0.1, 0.1], [0.0, 1e-3, 1e-3], [5.0, 5.0, 5.0])
    sim = make(result.x).run_simulation()
    return _package("SEIR", ["beta", "sigma", "gamma"], result, std,
                    {"I": sim["I"], "R": sim["R"]}, {"I": i_obs, "R": r_obs},
                    r0=result.x[0] / result.x[2])


def estimate_all(data: pd.DataFrame, population: float) -> dict:
    """Run all estimators; a failed estimator yields None and a logged error."""
    estimates = {}
    for name, func in (("si", estimate_si), ("sir", estimate_sir),
                       ("seir", estimate_seir)):
        try:
            estimates[name] = func(data, population)
            logger.info("%s estimation finished: %s", name.upper(),
                        estimates[name]["parameters"])
        except Exception as exc:  # keep the other estimators running
            logger.error("%s estimation failed: %s", name.upper(), exc)
            estimates[name] = None
    return estimates


def write_estimation_report(estimates: dict, path: Path | str) -> Path:
    """Write fitted parameters, standard errors and fit statistics to a text file."""
    lines = ["Parameter estimation results",
             "Data source: Hubei COVID-19 data (derived S, E, I, R series)",
             "Errors are approximate standard errors from the Jacobian.",
             ""]
    for name in ("si", "sir", "seir"):
        est = estimates.get(name)
        lines.append(f"[{name.upper()}]")
        if est is None:
            lines.append("  estimation failed or unavailable")
            lines.append("")
            continue
        for key, value in est["parameters"].items():
            err = est["std_errors"][key]
            lines.append(f"  {key} = {value:.6g} +/- {err:.3g}")
        if "R0" in est:
            lines.append(f"  R0 (beta/gamma, effective) = {est['R0']:.4f}")
        for var, val in est["rmse"].items():
            lines.append(f"  RMSE({var}) = {val:.4f}")
        lines.append(f"  optimiser success = {est['success']} ({est['message']})")
        lines.append("")
    return write_text_file(path, "\n".join(lines))
