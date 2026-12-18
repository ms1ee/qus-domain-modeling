"""Parameter estimation for the SIR and SEIR models fitted to observed data.

Least-squares fitting (scipy.optimize.least_squares, trust-region reflective) is run
from several starting points and the best solution is kept. Standard errors come
from the Gauss-Newton covariance approximation at the optimum.
"""
from __future__ import annotations

import logging
import math
from pathlib import Path
from typing import Dict, List, Sequence

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares

logger = logging.getLogger(__name__)


def _sir_rhs(y, t, beta, gamma, population):
    S, I, R = y
    new_cases = beta * S * I / population
    return [-new_cases, new_cases - gamma * I, gamma * I]


def _seir_rhs(y, t, beta, sigma, gamma, population):
    S, E, I, R = y
    new_exposed = beta * S * I / population
    return [-new_exposed, new_exposed - sigma * E, sigma * E - gamma * I, gamma * I]


def simulate_sir(beta, gamma, population, y0, times) -> np.ndarray:
    """Return an array (len(times), 3) with S, I, R."""
    return odeint(_sir_rhs, y0, times, args=(beta, gamma, population))


def simulate_seir(beta, sigma, gamma, population, y0, times) -> np.ndarray:
    """Return an array (len(times), 4) with S, E, I, R (beta is the effective beta*r)."""
    return odeint(_seir_rhs, y0, times, args=(beta, sigma, gamma, population))


def _multi_start_least_squares(residuals, starts: Sequence[Sequence[float]], lower, upper):
    """Run least squares from each starting point and return the best result."""
    best = None
    for x0 in starts:
        try:
            result = least_squares(
                residuals,
                x0=np.asarray(x0, dtype=float),
                bounds=(np.asarray(lower, float), np.asarray(upper, float)),
                method="trf",
                max_nfev=300,
            )
        except (ValueError, FloatingPointError) as exc:
            logger.warning("least squares failed from start %s: %s", x0, exc)
            continue
        if not np.all(np.isfinite(result.fun)):
            continue
        if best is None or result.cost < best.cost:
            best = result
    if best is None:
        raise RuntimeError("parameter estimation failed for all starting points")
    return best


def _standard_errors(fit) -> np.ndarray:
    """Approximate standard errors from J^T J and the residual variance."""
    jac = np.asarray(fit.jac, dtype=float)
    dof = max(len(fit.fun) - len(fit.x), 1)
    s2 = 2.0 * float(fit.cost) / dof
    try:
        covariance = np.linalg.pinv(jac.T @ jac) * s2
        return np.sqrt(np.maximum(np.diag(covariance), 0.0))
    except (np.linalg.LinAlgError, ValueError):
        return np.full(len(fit.x), np.nan)


def _rmse(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.sqrt(np.mean((a - b) ** 2)))


def _mae(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.mean(np.abs(a - b)))


class ParameterEstimator:
    """Fit SIR and SEIR models to observed I and R (and optional E) series."""

    def __init__(self, observed: Dict[str, np.ndarray], population: float):
        if population is None or not math.isfinite(population) or population <= 0:
            raise ValueError(f"population must be a positive finite number, got {population}")
        for key in ("I", "R"):
            if key not in observed:
                raise ValueError(f"observed data must contain '{key}'")
        self.population = float(population)
        self.I_obs = np.asarray(observed["I"], dtype=float)
        self.R_obs = np.asarray(observed["R"], dtype=float)
        self.E_obs = np.asarray(observed["E"], dtype=float) if "E" in observed else None
        n = len(self.I_obs)
        if len(self.R_obs) != n:
            raise ValueError("observed I and R must have the same length")
        if n < 3:
            raise ValueError("at least 3 observations are required for fitting")
        if not (np.all(np.isfinite(self.I_obs)) and np.all(np.isfinite(self.R_obs))):
            raise ValueError("observed data contains non-finite values")
        self.times = np.arange(n, dtype=float)
        self.scale_I = max(float(np.max(np.abs(self.I_obs))), 1.0)
        self.scale_R = max(float(np.max(np.abs(self.R_obs))), 1.0)

    def _metrics(self, I_fit: np.ndarray, R_fit: np.ndarray) -> Dict[str, float]:
        return {
            "I_rmse": _rmse(I_fit, self.I_obs),
            "I_mae": _mae(I_fit, self.I_obs),
            "R_rmse": _rmse(R_fit, self.R_obs),
            "R_mae": _mae(R_fit, self.R_obs),
        }

    def fit_sir(self) -> dict:
        """Estimate beta and gamma of the SIR model."""
        N = self.population
        I0 = max(float(self.I_obs[0]), 1.0)
        R0 = max(float(self.R_obs[0]), 0.0)
        y0 = np.array([N - I0 - R0, I0, R0])

        def residuals(theta):
            beta, gamma = theta
            traj = simulate_sir(beta, gamma, N, y0, self.times)
            return np.concatenate(
                [(traj[:, 1] - self.I_obs) / self.scale_I, (traj[:, 2] - self.R_obs) / self.scale_R]
            )

        fit = _multi_start_least_squares(
            residuals,
            starts=[(0.1, 0.05), (0.3, 0.1), (0.6, 0.2)],
            lower=[1e-6, 1e-6],
            upper=[5.0, 5.0],
        )
        beta, gamma = (float(v) for v in fit.x)
        traj = simulate_sir(beta, gamma, N, y0, self.times)
        errors = _standard_errors(fit)
        return {
            "model": "SIR",
            "parameter_names": ["beta", "gamma"],
            "estimates": [beta, gamma],
            "std_errors": [float(errors[0]), float(errors[1])],
            "basic_reproduction_number": beta / gamma if gamma > 0 else float("inf"),
            "metrics": self._metrics(traj[:, 1], traj[:, 2]),
            "success": bool(fit.success),
            "cost": float(fit.cost),
            "initial_state": {"S0": float(y0[0]), "I0": float(y0[1]), "R0": float(y0[2])},
            "trajectory": {"S": traj[:, 0], "I": traj[:, 1], "R": traj[:, 2]},
            "population": N,
        }

    def fit_seir(self) -> dict:
        """Estimate the effective transmission coefficient beta (= beta*r, r fixed to 1), sigma and gamma."""
        N = self.population
        I0 = max(float(self.I_obs[0]), 1.0)
        R0 = max(float(self.R_obs[0]), 0.0)
        E0 = max(float(self.E_obs[0]), 0.0) if self.E_obs is not None else 0.0
        y0 = np.array([N - E0 - I0 - R0, E0, I0, R0])

        def residuals(theta):
            beta, sigma, gamma = theta
            traj = simulate_seir(beta, sigma, gamma, N, y0, self.times)
            return np.concatenate(
                [(traj[:, 2] - self.I_obs) / self.scale_I, (traj[:, 3] - self.R_obs) / self.scale_R]
            )

        fit = _multi_start_least_squares(
            residuals,
            starts=[(0.3, 0.2, 0.1), (0.6, 0.3, 0.15), (0.2, 0.1, 0.05)],
            lower=[1e-6, 1e-3, 1e-3],
            upper=[10.0, 10.0, 10.0],
        )
        beta, sigma, gamma = (float(v) for v in fit.x)
        traj = simulate_seir(beta, sigma, gamma, N, y0, self.times)
        errors = _standard_errors(fit)
        return {
            "model": "SEIR",
            "parameter_names": ["beta_eff", "sigma", "gamma"],
            "estimates": [beta, sigma, gamma],
            "std_errors": [float(errors[0]), float(errors[1]), float(errors[2])],
            "basic_reproduction_number": beta / gamma if gamma > 0 else float("inf"),
            "metrics": self._metrics(traj[:, 2], traj[:, 3]),
            "success": bool(fit.success),
            "cost": float(fit.cost),
            "initial_state": {"S0": float(y0[0]), "E0": float(y0[1]), "I0": float(y0[2]), "R0": float(y0[3])},
            "trajectory": {"S": traj[:, 0], "E": traj[:, 1], "I": traj[:, 2], "R": traj[:, 3]},
            "population": N,
        }


def format_estimation_report(results: List[dict]) -> str:
    """Create the human-readable text of the parameter estimation results."""
    lines = ["Parameter estimation results", "=" * 60, ""]
    for res in results:
        lines.append(f"Model: {res['model']}")
        for name, est, se in zip(res["parameter_names"], res["estimates"], res["std_errors"]):
            lines.append(f"  {name} = {est:.6f} +/- {se:.6f} (standard error)")
        lines.append(f"  basic reproduction number R0 = {res['basic_reproduction_number']:.4f}")
        m = res["metrics"]
        lines.append(
            f"  fit errors: I RMSE={m['I_rmse']:.4f}, I MAE={m['I_mae']:.4f}, "
            f"R RMSE={m['R_rmse']:.4f}, R MAE={m['R_mae']:.4f}"
        )
        init = ", ".join(f"{k}={v:.2f}" for k, v in res["initial_state"].items())
        lines.append(f"  initial state: {init}")
        lines.append(f"  optimizer success: {res['success']}, cost={res['cost']:.6g}")
        lines.append("")
    lines.append("Notes:")
    lines.append("  SEIR beta_eff is the effective transmission coefficient beta*r with r fixed to 1.")
    lines.append("  Fits use observed infectious (I) and removed (R) series; errors are in cases.")
    return "\n".join(lines) + "\n"


def write_estimation_report(path, results: List[dict]) -> Path:
    """Write the parameter estimation report to ``path``."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(format_estimation_report(results), encoding="utf-8")
    return path
