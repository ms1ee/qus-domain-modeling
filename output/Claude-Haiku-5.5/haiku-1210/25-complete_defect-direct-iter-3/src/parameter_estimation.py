"""Parameter estimation for the SIR and SEIR models fitted to real data."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Callable, Sequence

import numpy as np
from scipy.optimize import OptimizeResult, least_squares

from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from validation import ensure_positive

logger = logging.getLogger(__name__)

PENALTY = 1e6


def _multistart_least_squares(
    residual: Callable[[np.ndarray], np.ndarray],
    starts: Sequence[Sequence[float]],
    lower: Sequence[float],
    upper: Sequence[float],
) -> OptimizeResult:
    """Run bounded least squares from several starting points and keep the best."""
    best: OptimizeResult | None = None
    for start in starts:
        try:
            result = least_squares(
                residual,
                x0=np.asarray(start, dtype=float),
                bounds=(np.asarray(lower, dtype=float), np.asarray(upper, dtype=float)),
                method="trf",
                x_scale="jac",
                max_nfev=500,
            )
        except (ValueError, FloatingPointError, ZeroDivisionError) as exc:
            logger.warning("least squares failed from start %s: %s", start, exc)
            continue
        if best is None or result.cost < best.cost:
            best = result
    if best is None:
        raise RuntimeError("parameter estimation failed for every starting point")
    return best


def _parameter_errors(result: OptimizeResult) -> np.ndarray:
    """Asymptotic standard errors from the Jacobian at the solution."""
    jac = result.jac
    n_obs = result.fun.size
    n_par = result.x.size
    dof = max(n_obs - n_par, 1)
    sum_squares = float(np.sum(result.fun ** 2))
    try:
        covariance = np.linalg.pinv(jac.T @ jac) * (sum_squares / dof)
        return np.sqrt(np.clip(np.diag(covariance), 0.0, None))
    except (np.linalg.LinAlgError, ValueError):
        return np.full(n_par, np.nan)


def _rmse(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.sqrt(np.mean((np.asarray(a) - np.asarray(b)) ** 2)))


def fit_sir(data: dict[str, np.ndarray], population: float, dt: float = 1.0) -> dict[str, Any]:
    """Fit beta and gamma of the SIR model to observed I and R series.

    ``data`` must contain arrays ``I`` and ``R`` (daily values, day 0 first).
    """
    n_pop = ensure_positive("population", population)
    i_obs = np.asarray(data["I"], dtype=float)
    r_obs = np.asarray(data["R"], dtype=float)
    n = i_obs.size
    if n < 4 or r_obs.size != n:
        raise ValueError("SIR fitting needs at least 4 aligned I and R observations")
    i0 = float(max(i_obs[0], 0.0))
    r0 = float(max(r_obs[0], 0.0))
    days = n - 1
    scale_i = max(float(np.max(np.abs(i_obs))), 1.0)
    scale_r = max(float(np.max(np.abs(r_obs))), 1.0)

    def build_config(theta: np.ndarray) -> dict[str, Any]:
        beta, gamma = float(theta[0]), float(theta[1])
        return {
            "N": n_pop,
            "beta": beta,
            "gamma": gamma,
            "I0": i0,
            "R0": r0,
            "days": days,
            "dt": dt,
        }

    def simulate(theta: np.ndarray) -> dict[str, Any]:
        return SIRModel(build_config(theta)).run_simulation()

    def residual(theta: np.ndarray) -> np.ndarray:
        try:
            sim = simulate(theta)
        except (ValueError, FloatingPointError):
            return np.full(2 * (n - 1), PENALTY)
        return np.concatenate(
            [(sim["I"][1:] - i_obs[1:]) / scale_i, (sim["R"][1:] - r_obs[1:]) / scale_r]
        )

    starts = [(b, g) for b in (0.1, 0.3, 0.6) for g in (0.05, 0.2)]
    result = _multistart_least_squares(residual, starts, [1e-4, 1e-4], [5.0, 2.0])
    errors = _parameter_errors(result)
    predicted = simulate(result.x)
    beta, gamma = float(result.x[0]), float(result.x[1])
    return {
        "model": "SIR",
        "parameters": {"beta": beta, "gamma": gamma},
        "std_errors": {"beta": float(errors[0]), "gamma": float(errors[1])},
        "derived": {"R0": beta / gamma},
        "rmse": {
            "I": _rmse(predicted["I"], i_obs),
            "R": _rmse(predicted["R"], r_obs),
        },
        "cost": float(result.cost),
        "success": bool(result.success),
        "predicted": {
            "S": predicted["S"],
            "I": predicted["I"],
            "R": predicted["R"],
            "time": predicted["time"],
        },
        "config": build_config(result.x),
    }


def fit_seir(data: dict[str, np.ndarray], population: float, dt: float = 1.0) -> dict[str, Any]:
    """Fit beta, sigma and gamma of the SEIR model to observed I and R series.

    The exposed series is an estimate, so only I and R enter the residuals.
    """
    n_pop = ensure_positive("population", population)
    i_obs = np.asarray(data["I"], dtype=float)
    r_obs = np.asarray(data["R"], dtype=float)
    e_init = np.asarray(data.get("E", np.zeros_like(i_obs)), dtype=float)
    n = i_obs.size
    if n < 4 or r_obs.size != n:
        raise ValueError("SEIR fitting needs at least 4 aligned I and R observations")
    e0 = float(max(e_init[0], 0.0))
    i0 = float(max(i_obs[0], 0.0))
    r0 = float(max(r_obs[0], 0.0))
    days = n - 1
    scale_i = max(float(np.max(np.abs(i_obs))), 1.0)
    scale_r = max(float(np.max(np.abs(r_obs))), 1.0)

    def build_config(theta: np.ndarray) -> dict[str, Any]:
        return {
            "N": n_pop,
            "beta": float(theta[0]),
            "sigma": float(theta[1]),
            "gamma": float(theta[2]),
            "E0": e0,
            "I0": i0,
            "R0": r0,
            "days": days,
            "dt": dt,
        }

    def simulate(theta: np.ndarray) -> dict[str, Any]:
        return SEIRModel(build_config(theta)).run_simulation()

    def residual(theta: np.ndarray) -> np.ndarray:
        try:
            sim = simulate(theta)
        except (ValueError, FloatingPointError):
            return np.full(2 * (n - 1), PENALTY)
        return np.concatenate(
            [(sim["I"][1:] - i_obs[1:]) / scale_i, (sim["R"][1:] - r_obs[1:]) / scale_r]
        )

    starts = [
        (b, s, g) for b in (0.2, 0.5) for s in (0.1, 0.3) for g in (0.05, 0.2)
    ]
    result = _multistart_least_squares(
        residual, starts, [1e-4, 1e-2, 1e-3], [5.0, 2.0, 2.0]
    )
    errors = _parameter_errors(result)
    predicted = simulate(result.x)
    beta, sigma, gamma = (float(v) for v in result.x)
    return {
        "model": "SEIR",
        "parameters": {"beta": beta, "sigma": sigma, "gamma": gamma},
        "std_errors": {
            "beta": float(errors[0]),
            "sigma": float(errors[1]),
            "gamma": float(errors[2]),
        },
        "derived": {"R0": beta / gamma},
        "rmse": {
            "I": _rmse(predicted["I"], i_obs),
            "R": _rmse(predicted["R"], r_obs),
        },
        "cost": float(result.cost),
        "success": bool(result.success),
        "predicted": {
            "S": predicted["S"],
            "E": predicted["E"],
            "I": predicted["I"],
            "R": predicted["R"],
            "time": predicted["time"],
        },
        "config": build_config(result.x),
    }


def write_parameter_report(
    path: Path | str,
    fits: dict[str, dict[str, Any]],
    population: float,
    n_days: int,
) -> Path:
    """Write fitted parameter values, standard errors and fit statistics to a text file."""
    lines = [
        "Parameter estimation results",
        "=" * 40,
        f"Population N: {population:.0f}",
        f"Observed days: {n_days}",
        "",
    ]
    for name, fit in fits.items():
        lines.append(f"[{name} model]")
        for param, value in fit["parameters"].items():
            error = fit["std_errors"].get(param, float("nan"))
            lines.append(f"{param} = {value:.6g} +/- {error:.3g}")
        for key, value in fit["derived"].items():
            lines.append(f"{key} = {value:.6g}")
        lines.append(f"RMSE(I) = {fit['rmse']['I']:.6g}")
        lines.append(f"RMSE(R) = {fit['rmse']['R']:.6g}")
        lines.append(f"Least-squares cost = {fit['cost']:.6g}")
        lines.append(f"Converged = {fit['success']}")
        lines.append("")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        target.write_text("\n".join(lines), encoding="utf-8")
    except OSError as exc:
        raise ValueError(f"cannot write parameter report {target}: {exc}") from exc
    return target
