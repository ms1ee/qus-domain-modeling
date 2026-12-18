"""Least-squares parameter estimation for SIR and SEIR models using real data."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

from models.seir_model import SEIRModel
from models.sir_model import SIRModel


@dataclass
class ModelParameter:
    """A fitted parameter with its standard error."""

    name: str
    value: float
    error: float


@dataclass
class EstimationResult:
    """Outcome of a parameter fit."""

    model: str
    method: str
    convergence_status: bool
    parameters: List[ModelParameter]
    rmse: float
    cost: float
    message: str
    extra: Dict[str, float] = field(default_factory=dict)

    def value_of(self, name: str) -> float:
        """Return the fitted value for a parameter name."""
        for param in self.parameters:
            if param.name == name:
                return param.value
        raise KeyError(name)


def _standard_errors(jacobian: np.ndarray, residuals: np.ndarray,
                     n_params: int) -> np.ndarray:
    """Asymptotic standard errors from the Jacobian and residual variance."""
    dof = max(residuals.size - n_params, 1)
    s2 = float(np.sum(residuals ** 2) / dof)
    try:
        covariance = np.linalg.pinv(jacobian.T @ jacobian) * s2
        return np.sqrt(np.abs(np.diag(covariance)))
    except np.linalg.LinAlgError:
        return np.full(n_params, np.nan)


def _least_squares_fit(model_name, residual_fn, x0, lower, upper, names,
                       extra_fn=None) -> EstimationResult:
    """Run a bounded trust-region least-squares fit and package the result."""
    fit = least_squares(residual_fn, np.asarray(x0, float),
                        bounds=(lower, upper), method="trf", max_nfev=300)
    errors = _standard_errors(fit.jac, fit.fun, len(x0))
    parameters = [ModelParameter(n, float(v), float(e))
                  for n, v, e in zip(names, fit.x, errors)]
    extra = extra_fn(fit.x) if extra_fn else {}
    return EstimationResult(
        model=model_name,
        method="least_squares (trust-region reflective)",
        convergence_status=bool(fit.success),
        parameters=parameters,
        rmse=float(np.sqrt(np.mean(fit.fun ** 2))),
        cost=float(fit.cost),
        message=str(fit.message),
        extra=extra,
    )


def _initial_conditions(processed: pd.DataFrame):
    """Initial conditions taken from the first observed day."""
    e0 = max(float(processed["E"].iloc[0]), 0.0)
    i0 = max(float(processed["I"].iloc[0]), 1.0)
    r0 = max(float(processed["R"].iloc[0]), 0.0)
    return e0, i0, r0


def fit_sir(processed: pd.DataFrame, population: float, dt: float = 0.1) -> EstimationResult:
    """Fit beta and gamma of the SIR model to observed I and R."""
    if len(processed) < 3:
        raise ValueError("at least three observations are required for fitting")
    i_obs = processed["I"].to_numpy(float)
    r_obs = processed["R"].to_numpy(float)
    days = len(i_obs) - 1
    _, i0, r0 = _initial_conditions(processed)
    scale = max(float(np.max(i_obs)), float(np.max(r_obs)), 1.0)

    def residuals(x):
        try:
            out = SIRModel({"N": population, "beta": float(x[0]),
                            "gamma": float(x[1]), "I0": i0, "R0": r0,
                            "days": days, "dt": dt}).run_simulation()
        except ValueError:
            return np.full(2 * (days + 1), 1e3)
        return np.concatenate(((out["I"] - i_obs) / scale,
                               (out["R"] - r_obs) / scale))

    return _least_squares_fit(
        "SIR", residuals, x0=[0.3, 0.1], lower=[1e-4, 1e-4], upper=[5.0, 5.0],
        names=["beta", "gamma"],
        extra_fn=lambda x: {"R0_basic": float(x[0] / x[1])})


def fit_seir(processed: pd.DataFrame, population: float, dt: float = 0.1) -> EstimationResult:
    """Fit beta_eff (with contact rate 1), sigma and gamma of SEIR to observed I and R."""
    if len(processed) < 3:
        raise ValueError("at least three observations are required for fitting")
    i_obs = processed["I"].to_numpy(float)
    r_obs = processed["R"].to_numpy(float)
    days = len(i_obs) - 1
    e0, i0, r0 = _initial_conditions(processed)
    scale = max(float(np.max(i_obs)), float(np.max(r_obs)), 1.0)

    def residuals(x):
        try:
            out = SEIRModel({"N": population, "beta": float(x[0]), "sigma": float(x[1]),
                             "gamma": float(x[2]), "r": 1.0, "E0": e0, "I0": i0,
                             "R0": r0, "days": days, "dt": dt}).run_simulation()
        except ValueError:
            return np.full(2 * (days + 1), 1e3)
        return np.concatenate(((out["I"] - i_obs) / scale,
                               (out["R"] - r_obs) / scale))

    return _least_squares_fit(
        "SEIR", residuals, x0=[0.3, 0.2, 0.1],
        lower=[1e-4, 1e-3, 1e-3], upper=[5.0, 2.0, 2.0],
        names=["beta_eff", "sigma", "gamma"],
        extra_fn=lambda x: {"R0_basic": float(x[0] / x[2])})


def simulate_sir(params: Dict[str, float], processed: pd.DataFrame,
                 population: float, dt: float = 0.1) -> Dict[str, np.ndarray]:
    """Simulate the SIR model with fitted parameters over the observation window."""
    _, i0, r0 = _initial_conditions(processed)
    return SIRModel({"N": population, "beta": params["beta"], "gamma": params["gamma"],
                     "I0": i0, "R0": r0, "days": len(processed) - 1,
                     "dt": dt}).run_simulation()


def simulate_seir(params: Dict[str, float], processed: pd.DataFrame,
                  population: float, dt: float = 0.1) -> Dict[str, np.ndarray]:
    """Simulate the SEIR model with fitted parameters over the observation window."""
    e0, i0, r0 = _initial_conditions(processed)
    return SEIRModel({"N": population, "beta": params["beta_eff"],
                      "sigma": params["sigma"], "gamma": params["gamma"], "r": 1.0,
                      "E0": e0, "I0": i0, "R0": r0, "days": len(processed) - 1,
                      "dt": dt}).run_simulation()


def write_parameter_estimation(results: List[EstimationResult], path,
                               source_info: Dict[str, object]) -> Path:
    """Write fitted values, standard errors and relative errors to a text file."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Parameter estimation results", "=" * 40]
    for key, value in source_info.items():
        lines.append(f"{key}: {value}")
    for result in results:
        lines += ["", f"Model: {result.model}", f"Method: {result.method}",
                  f"Convergence: {result.convergence_status} ({result.message})",
                  f"RMSE (normalized residuals): {result.rmse:.6f}",
                  f"Cost: {result.cost:.6f}",
                  f"{'Parameter':<12}{'Value':>14}{'StdError':>14}{'RelError(%)':>14}"]
        for param in result.parameters:
            rel = (abs(param.error / param.value) * 100.0
                   if param.value != 0 else float('nan'))
            lines.append(f"{param.name:<12}{param.value:>14.6f}"
                         f"{param.error:>14.6f}{rel:>14.2f}")
        for key, value in result.extra.items():
            lines.append(f"{key}: {value:.4f}")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out
