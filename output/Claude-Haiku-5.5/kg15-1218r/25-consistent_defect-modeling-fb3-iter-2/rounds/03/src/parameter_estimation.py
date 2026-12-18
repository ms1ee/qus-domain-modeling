"""Parameter estimation for the SIR and SEIR models fitted to real data."""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import numpy as np
import pandas as pd
from scipy.integrate import odeint
from scipy.optimize import least_squares

logger = logging.getLogger(__name__)


@dataclass
class EstimationResult:
    """Fitted parameters and error measures for one model."""

    model: str
    fitted_beta: float
    fitted_gamma: float
    fitted_sigma: float
    estimation_error: float
    rmse_infectious: float
    rmse_recovered: float
    std_errors: Dict[str, float] = field(default_factory=dict)
    success: bool = False
    message: str = ""


def _sir_rhs(y, _t, beta, gamma, population):
    s, i, r = y
    new = beta * s * i / population
    return [-new, new - gamma * i, gamma * i]


def _seir_rhs(y, _t, beta, sigma, gamma, population):
    s, e, i, r = y
    force = beta * s * i / population
    return [-force, force - sigma * e, sigma * e - gamma * i, gamma * i]


def sir_trajectory(beta, gamma, population, initial, times) -> np.ndarray:
    """Solve the SIR ODE; returns array (len(times), 3) with columns S, I, R."""
    return odeint(_sir_rhs, list(initial), np.asarray(times, float),
                  args=(beta, gamma, float(population)))


def seir_trajectory(beta, sigma, gamma, population, initial, times) -> np.ndarray:
    """Solve the SEIR ODE; returns array (len(times), 4) with columns S, E, I, R."""
    return odeint(_seir_rhs, list(initial), np.asarray(times, float),
                  args=(beta, sigma, gamma, float(population)))


def _rmse(predicted, observed) -> float:
    diff = np.asarray(predicted, float) - np.asarray(observed, float)
    return float(math.sqrt(np.mean(diff ** 2)))


def _standard_errors(result, names: Sequence[str]) -> Dict[str, float]:
    """Asymptotic standard errors from the Jacobian of the least-squares problem."""
    n_par = len(result.x)
    n_obs = len(result.fun)
    try:
        dof = max(n_obs - n_par, 1)
        scale = 2.0 * result.cost / dof
        cov = np.linalg.pinv(result.jac.T @ result.jac) * scale
        errors = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except (np.linalg.LinAlgError, ValueError):
        errors = np.full(n_par, np.nan)
    return {name: float(value) for name, value in zip(names, errors)}


class ParameterEstimator:
    """Least-squares parameter estimation with multiple starting points."""

    SUPPORTED_ALGORITHMS = ("least_squares",)

    def __init__(self, algorithm: str = "least_squares", max_iterations: int = 200) -> None:
        if algorithm not in self.SUPPORTED_ALGORITHMS:
            raise ValueError(f"unsupported algorithm {algorithm!r}; use one of {self.SUPPORTED_ALGORITHMS}")
        if max_iterations < 1:
            raise ValueError("max_iterations must be at least 1")
        self.algorithm = algorithm
        self.max_iterations = int(max_iterations)

    def _fit(self, residual_fn, starts, lower, upper):
        best = None
        for x0 in starts:
            try:
                res = least_squares(
                    residual_fn,
                    np.asarray(x0, float),
                    bounds=(lower, upper),
                    max_nfev=self.max_iterations,
                    xtol=1e-10,
                    ftol=1e-10,
                    gtol=1e-10,
                )
            except (ValueError, FloatingPointError, RuntimeError) as exc:
                logger.warning("least-squares run from %s failed: %s", x0, exc)
                continue
            if best is None or res.cost < best.cost:
                best = res
        if best is None:
            raise RuntimeError("parameter estimation failed for every starting point")
        return best

    @staticmethod
    def _prepare_series(population, *series) -> Tuple[float, List[np.ndarray]]:
        if population is None or not math.isfinite(float(population)) or population <= 0:
            raise ValueError("population must be a positive finite number")
        arrays = []
        for values in series:
            arr = np.asarray(values, dtype=float)
            if arr.ndim != 1 or arr.size < 3:
                raise ValueError("observed series must be 1-D with at least 3 points")
            if not np.all(np.isfinite(arr)):
                raise ValueError("observed series contains non-finite values")
            arrays.append(arr)
        return float(population), arrays

    def fit_sir(self, population, infectious, recovered) -> EstimationResult:
        """Fit beta and gamma of the SIR model to infectious and recovered series."""
        population, (inf_obs, rec_obs) = self._prepare_series(population, infectious, recovered)
        i0, r0 = inf_obs[0], rec_obs[0]
        s0 = population - i0 - r0
        if s0 < 0:
            raise ValueError("initial infectious + recovered exceed the population")
        times = np.arange(inf_obs.size, dtype=float)
        scale_i = max(float(np.max(np.abs(inf_obs))), 1.0)
        scale_r = max(float(np.max(np.abs(rec_obs))), 1.0)

        def residuals(p):
            traj = sir_trajectory(p[0], p[1], population, (s0, i0, r0), times)
            return np.nan_to_num(np.concatenate([
                (traj[:, 1] - inf_obs) / scale_i,
                (traj[:, 2] - rec_obs) / scale_r,
            ]))

        res = self._fit(residuals,
                        starts=[[0.1, 0.05], [0.3, 0.1], [1.0, 0.5]],
                        lower=[0.0, 0.0], upper=[10.0, 10.0])
        traj = sir_trajectory(res.x[0], res.x[1], population, (s0, i0, r0), times)
        return EstimationResult(
            model="SIR",
            fitted_beta=float(res.x[0]),
            fitted_gamma=float(res.x[1]),
            fitted_sigma=float("nan"),
            estimation_error=float(math.sqrt(np.mean(res.fun ** 2))),
            rmse_infectious=_rmse(traj[:, 1], inf_obs),
            rmse_recovered=_rmse(traj[:, 2], rec_obs),
            std_errors=_standard_errors(res, ("beta", "gamma")),
            success=bool(res.success),
            message=str(res.message),
        )

    def fit_seir(self, population, exposed, infectious, recovered) -> EstimationResult:
        """Fit the effective transmission rate beta*r, sigma and gamma of the SEIR model.

        The fitted ``fitted_beta`` is the effective contact transmission rate (beta * r).
        Residuals use the infectious and recovered series; the exposed series
        provides the initial condition.
        """
        population, (exp_obs, inf_obs, rec_obs) = self._prepare_series(
            population, exposed, infectious, recovered
        )
        e0, i0, r0 = exp_obs[0], inf_obs[0], rec_obs[0]
        s0 = population - e0 - i0 - r0
        if s0 < 0:
            raise ValueError("initial compartments exceed the population")
        times = np.arange(inf_obs.size, dtype=float)
        scale_i = max(float(np.max(np.abs(inf_obs))), 1.0)
        scale_r = max(float(np.max(np.abs(rec_obs))), 1.0)

        def residuals(p):
            traj = seir_trajectory(p[0], p[1], p[2], population, (s0, e0, i0, r0), times)
            return np.nan_to_num(np.concatenate([
                (traj[:, 2] - inf_obs) / scale_i,
                (traj[:, 3] - rec_obs) / scale_r,
            ]))

        res = self._fit(residuals,
                        starts=[[0.3, 0.1, 0.05], [0.8, 0.2, 0.1], [0.1, 0.05, 0.02]],
                        lower=[0.0, 0.0, 0.0], upper=[10.0, 10.0, 10.0])
        traj = seir_trajectory(res.x[0], res.x[1], res.x[2], population, (s0, e0, i0, r0), times)
        return EstimationResult(
            model="SEIR",
            fitted_beta=float(res.x[0]),
            fitted_gamma=float(res.x[2]),
            fitted_sigma=float(res.x[1]),
            estimation_error=float(math.sqrt(np.mean(res.fun ** 2))),
            rmse_infectious=_rmse(traj[:, 2], inf_obs),
            rmse_recovered=_rmse(traj[:, 3], rec_obs),
            std_errors=_standard_errors(res, ("beta_eff", "sigma", "gamma")),
            success=bool(res.success),
            message=str(res.message),
        )

    def estimate_all(self, compartments: pd.DataFrame, population: float) -> Dict[str, EstimationResult]:
        """Fit both SIR and SEIR models to the daily compartments table."""
        exposed = compartments["E"].to_numpy(dtype=float)
        infectious = compartments["I"].to_numpy(dtype=float)
        recovered = compartments["R"].to_numpy(dtype=float)
        return {
            "SIR": self.fit_sir(population, infectious, recovered),
            "SEIR": self.fit_seir(population, exposed, infectious, recovered),
        }


def write_estimation_report(path, results: Dict[str, EstimationResult], population: float,
                            source: str, n_days: int, r0_contact: float) -> str:
    """Write output/results/parameter_estimation.txt with fitted values and errors."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Parameter estimation results",
        "============================",
        f"source data: {source}",
        f"population N: {population:.0f}",
        f"observations: {n_days} daily records",
        "fitting method: least squares (scipy.optimize.least_squares), bounded",
        "",
    ]
    sir = results.get("SIR")
    if sir is not None:
        r0 = sir.fitted_beta / sir.fitted_gamma if sir.fitted_gamma > 0 else float("inf")
        lines += [
            "[SIR]",
            f"fitted beta      = {sir.fitted_beta:.6f} (std. error {sir.std_errors.get('beta', float('nan')):.6f})",
            f"fitted gamma     = {sir.fitted_gamma:.6f} (std. error {sir.std_errors.get('gamma', float('nan')):.6f})",
            f"R0 = beta/gamma  = {r0:.4f}",
            f"normalized RMSE  = {sir.estimation_error:.6f}",
            f"RMSE infectious  = {sir.rmse_infectious:.2f}",
            f"RMSE recovered   = {sir.rmse_recovered:.2f}",
            f"converged        = {sir.success} ({sir.message})",
            "",
        ]
    seir = results.get("SEIR")
    if seir is not None:
        r0 = seir.fitted_beta / seir.fitted_gamma if seir.fitted_gamma > 0 else float("inf")
        lines += [
            "[SEIR]",
            f"fitted beta*r   = {seir.fitted_beta:.6f} (std. error {seir.std_errors.get('beta_eff', float('nan')):.6f})",
            f"fitted sigma    = {seir.fitted_sigma:.6f} (std. error {seir.std_errors.get('sigma', float('nan')):.6f})",
            f"fitted gamma    = {seir.fitted_gamma:.6f} (std. error {seir.std_errors.get('gamma', float('nan')):.6f})",
            f"fitted beta (per-contact, r = {r0_contact:g}) = {seir.fitted_beta / r0_contact:.6f}",
            f"R0 = beta*r/gamma = {r0:.4f}",
            f"normalized RMSE = {seir.estimation_error:.6f}",
            f"RMSE infectious = {seir.rmse_infectious:.2f}",
            f"RMSE recovered  = {seir.rmse_recovered:.2f}",
            f"converged       = {seir.success} ({seir.message})",
            "",
        ]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(out)
