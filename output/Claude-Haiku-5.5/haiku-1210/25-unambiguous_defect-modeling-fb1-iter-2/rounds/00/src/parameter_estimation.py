"""Parameter estimation for SI, SIR and SEIR models fitted to observed data."""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List

import numpy as np
import pandas as pd
from scipy.optimize import least_squares, minimize

from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from reporting import write_text_file

LOGGER = logging.getLogger(__name__)

SUPPORTED_METHODS = ("least_squares", "nelder_mead")
PARAM_LOWER = 1e-6
PARAM_UPPER = 5.0
PENALTY = 1e6


@dataclass
class ParameterEstimate:
    """A fitted parameter with its standard error and the method used."""

    name: str
    fitted_value: float
    error: float
    method: str
    model: str

    @property
    def relative_error(self) -> float:
        """Standard error divided by the fitted value."""
        if self.fitted_value == 0:
            return float("nan")
        return abs(self.error / self.fitted_value)


def initial_conditions(states: pd.DataFrame, population: float) -> Dict[str, float]:
    """Initial compartment values taken from the first day of the data."""
    e0 = max(float(states["E"].iloc[0]), 0.0)
    i0 = max(float(states["I"].iloc[0]), 1.0)
    r0 = max(float(states["R"].iloc[0]), 0.0)
    s0 = population - e0 - i0 - r0
    if s0 < 0:
        raise ValueError("initial compartments exceed the population")
    return {"S0": s0, "E0": e0, "I0": i0, "R0": r0}


def predict_si(beta: float, population: float, i0: float, days: int, dt: float) -> np.ndarray:
    """Infectious counts predicted by the SI model (contact rate r = 1)."""
    model = SIModel(
        {"N": population, "beta": beta, "r": 1.0, "S0": population - i0, "I0": i0, "days": days, "dt": dt}
    )
    return model.run_simulation()["I"]


def predict_sir(
    beta: float, gamma: float, population: float, i0: float, r0: float, days: int, dt: float
) -> Dict[str, np.ndarray]:
    """SIR trajectories for the given parameters and initial values."""
    model = SIRModel(
        {
            "N": population,
            "beta": beta,
            "gamma": gamma,
            "S0": population - i0 - r0,
            "I0": i0,
            "R0": r0,
            "days": days,
            "dt": dt,
        }
    )
    return model.run_simulation()


def predict_seir(
    beta: float,
    sigma: float,
    gamma: float,
    population: float,
    e0: float,
    i0: float,
    r0: float,
    days: int,
    dt: float,
) -> Dict[str, object]:
    """SEIR trajectories (contact rate r = 1, so beta is the effective rate)."""
    model = SEIRModel(
        {
            "N": population,
            "beta": beta,
            "sigma": sigma,
            "gamma": gamma,
            "r": 1.0,
            "S0": population - e0 - i0 - r0,
            "E0": e0,
            "I0": i0,
            "R0": r0,
            "days": days,
            "dt": dt,
        }
    )
    return model.run_simulation()


def _guarded(residual_fn: Callable[[np.ndarray], np.ndarray], size: int) -> Callable[[np.ndarray], np.ndarray]:
    """Wrap a residual function so that failures yield a large finite penalty."""

    def wrapped(x: np.ndarray) -> np.ndarray:
        try:
            residuals = np.asarray(residual_fn(x), dtype=float)
        except (ValueError, FloatingPointError, ZeroDivisionError, OverflowError):
            return np.full(size, PENALTY)
        return np.where(np.isfinite(residuals), residuals, PENALTY)

    return wrapped


def _numerical_standard_errors(residual_fn: Callable[[np.ndarray], np.ndarray], x: np.ndarray) -> np.ndarray:
    """Standard errors from the finite-difference Jacobian at the optimum."""
    base = residual_fn(x)
    m, n = base.size, x.size
    jac = np.zeros((m, n))
    for i in range(n):
        h = 1e-5 * max(abs(x[i]), 1e-3)
        up = x.copy()
        down = x.copy()
        up[i] += h
        down[i] -= h
        jac[:, i] = (residual_fn(up) - residual_fn(down)) / (2.0 * h)
    dof = max(m - n, 1)
    s2 = float(base @ base) / dof
    try:
        covariance = np.linalg.pinv(jac.T @ jac) * s2
        return np.sqrt(np.abs(np.diag(covariance)))
    except np.linalg.LinAlgError:
        return np.full(n, np.nan)


def _optimize(
    residual_fn: Callable[[np.ndarray], np.ndarray], x0: List[float], method: str
) -> tuple:
    """Fit parameters with the requested algorithm; returns (values, errors)."""
    if method not in SUPPORTED_METHODS:
        raise ValueError(f"unsupported estimation method {method!r}")
    lower = np.full(len(x0), PARAM_LOWER)
    upper = np.full(len(x0), PARAM_UPPER)
    start = np.clip(np.asarray(x0, dtype=float), lower * 1.01, upper * 0.99)

    if method == "least_squares":
        result = least_squares(
            residual_fn, start, bounds=(lower, upper), method="trf", x_scale="jac", max_nfev=300
        )
        x = result.x
    else:
        result = minimize(
            lambda v: float(np.sum(residual_fn(v) ** 2)),
            start,
            method="Nelder-Mead",
            bounds=list(zip(lower, upper)),
            options={"maxiter": 4000, "xatol": 1e-9, "fatol": 1e-12},
        )
        x = np.clip(result.x, lower, upper)

    if not np.all(np.isfinite(x)):
        raise ValueError("parameter estimation produced non-finite values")
    errors = _numerical_standard_errors(residual_fn, x)
    LOGGER.info("Fitted parameters %s with %s (SE %s)", np.round(x, 6), method, np.round(errors, 6))
    return x, errors


def fit_si(states: pd.DataFrame, population: float, method: str = "least_squares", dt: float = 0.5) -> Dict[str, ParameterEstimate]:
    """Fit the SI transmission rate beta to the active-case series."""
    obs = states["I"].to_numpy(dtype=float)
    days = len(obs) - 1
    ic = initial_conditions(states, population)
    scale = max(float(np.max(obs)), 1.0)

    def residual(x: np.ndarray) -> np.ndarray:
        pred = predict_si(float(x[0]), population, ic["I0"], days, dt)
        return (pred - obs) / scale

    values, errors = _optimize(_guarded(residual, len(obs)), [0.2], method)
    return {"beta": ParameterEstimate("beta", float(values[0]), float(errors[0]), method, "SI")}


def fit_sir(states: pd.DataFrame, population: float, method: str = "least_squares", dt: float = 0.5) -> Dict[str, ParameterEstimate]:
    """Fit beta and gamma of the SIR model to active cases and removed counts."""
    obs_i = states["I"].to_numpy(dtype=float)
    obs_r = states["R"].to_numpy(dtype=float)
    days = len(obs_i) - 1
    ic = initial_conditions(states, population)
    scale_i = max(float(np.max(obs_i)), 1.0)
    scale_r = max(float(np.max(obs_r)), 1.0)

    def residual(x: np.ndarray) -> np.ndarray:
        pred = predict_sir(float(x[0]), float(x[1]), population, ic["I0"], ic["R0"], days, dt)
        return np.concatenate([(pred["I"] - obs_i) / scale_i, (pred["R"] - obs_r) / scale_r])

    values, errors = _optimize(_guarded(residual, 2 * len(obs_i)), [0.3, 0.1], method)
    beta, gamma = float(values[0]), float(values[1])
    se_beta, se_gamma = float(errors[0]), float(errors[1])
    r0 = beta / gamma if gamma > 0 else float("nan")
    if beta > 0 and gamma > 0 and np.isfinite(se_beta) and np.isfinite(se_gamma):
        r0_error = r0 * math.sqrt((se_beta / beta) ** 2 + (se_gamma / gamma) ** 2)
    else:
        r0_error = float("nan")
    return {
        "beta": ParameterEstimate("beta", beta, se_beta, method, "SIR"),
        "gamma": ParameterEstimate("gamma", gamma, se_gamma, method, "SIR"),
        "R0": ParameterEstimate("R0", r0, r0_error, method, "SIR"),
    }


def fit_seir(states: pd.DataFrame, population: float, method: str = "least_squares", dt: float = 0.5) -> Dict[str, ParameterEstimate]:
    """Fit beta, sigma and gamma of the SEIR model to exposed, active and removed series."""
    obs_e = states["E"].to_numpy(dtype=float)
    obs_i = states["I"].to_numpy(dtype=float)
    obs_r = states["R"].to_numpy(dtype=float)
    days = len(obs_i) - 1
    ic = initial_conditions(states, population)
    scale_e = max(float(np.max(obs_e)), 1.0)
    scale_i = max(float(np.max(obs_i)), 1.0)
    scale_r = max(float(np.max(obs_r)), 1.0)

    def residual(x: np.ndarray) -> np.ndarray:
        pred = predict_seir(
            float(x[0]), float(x[1]), float(x[2]), population,
            ic["E0"], ic["I0"], ic["R0"], days, dt,
        )
        return np.concatenate([
            (pred["E"] - obs_e) / scale_e,
            (pred["I"] - obs_i) / scale_i,
            (pred["R"] - obs_r) / scale_r,
        ])

    values, errors = _optimize(_guarded(residual, 3 * len(obs_i)), [0.3, 0.2, 0.1], method)
    names = ("beta", "sigma", "gamma")
    return {
        name: ParameterEstimate(name, float(values[k]), float(errors[k]), method, "SEIR")
        for k, name in enumerate(names)
    }


def estimate_all_models(
    states: pd.DataFrame, population: float, method: str = "least_squares", dt: float = 0.5
) -> Dict[str, Dict[str, ParameterEstimate]]:
    """Fit SI, SIR and SEIR models to the derived data."""
    if method not in SUPPORTED_METHODS:
        raise ValueError(f"unsupported estimation method {method!r}")
    return {
        "SI": fit_si(states, population, method, dt),
        "SIR": fit_sir(states, population, method, dt),
        "SEIR": fit_seir(states, population, method, dt),
    }


def estimate_lines(estimates: Dict[str, Dict[str, ParameterEstimate]]) -> List[str]:
    """Text lines summarising the fitted parameters and errors."""
    lines: List[str] = []
    for model in ("SI", "SIR", "SEIR"):
        params = estimates.get(model, {})
        if not params:
            continue
        lines.append(f"[{model}]")
        for name, est in params.items():
            lines.append(
                f"  {name} = {est.fitted_value:.6g}, error (SE) = {est.error:.4g}, "
                f"relative error = {est.relative_error:.2%}, method = {est.method}"
            )
    return lines


def write_parameter_estimation(
    path: object,
    estimates: Dict[str, Dict[str, ParameterEstimate]],
    method: str,
    population: float,
    data_lines: List[str],
) -> Path:
    """Write output/results/parameter_estimation.txt."""
    lines = [
        "Parameter estimation results",
        "=" * 60,
        f"Method: {method}",
        f"Total population N: {population:,.0f}",
    ]
    lines += data_lines
    lines.append("")
    lines += estimate_lines(estimates)
    lines.append("")
    lines.append("Note: SI and SEIR fits use contact rate r = 1, so beta is the effective rate beta*r.")
    lines.append("Note: error is the standard error from the finite-difference Jacobian at the optimum.")
    return write_text_file(path, lines)
