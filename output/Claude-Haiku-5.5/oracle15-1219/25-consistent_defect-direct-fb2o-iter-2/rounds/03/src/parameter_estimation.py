"""Parameter estimation for SIR and SEIR models fitted to observed data.

Estimation uses multi-start bounded least squares (scipy.optimize.least_squares)
on normalised residuals. A Powell minimisation of the sum of squares is run as
an independent cross-check. Standard errors come from the Jacobian at the
optimum: cov = (J^T J)^-1 * s^2 with s^2 = SSR / (n - p).
"""

from __future__ import annotations

import logging
import math
from pathlib import Path
from typing import Any, Dict, Optional, Sequence, Tuple, Union

import numpy as np
from scipy.optimize import least_squares, minimize

from models.seir_model import SEIRModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

FIT_DT = 0.5  # integration step used during fitting (days)


def _scale(series: np.ndarray) -> float:
    """Normalisation constant for residuals (largest absolute value)."""
    value = float(np.max(np.abs(series))) if series.size else 0.0
    return value if value > 0 else 1.0


def _errors(pred: np.ndarray, obs: np.ndarray) -> Tuple[float, float]:
    """Return (MSE, MAE) between prediction and observation arrays."""
    diff = np.asarray(pred, float) - np.asarray(obs, float)
    return float(np.mean(diff ** 2)), float(np.mean(np.abs(diff)))


def _simulate_sir(params: Sequence[float], N: float, I0: float, R0: float,
                  days: int) -> Dict[str, np.ndarray]:
    beta, gamma = float(params[0]), float(params[1])
    model = SIRModel({"N": N, "beta": beta, "gamma": gamma, "S0": None,
                      "I0": I0, "R0": R0, "days": days, "dt": FIT_DT})
    return model.run_simulation()


def _simulate_seir(params: Sequence[float], N: float, E0: float, I0: float,
                   R0: float, days: int) -> Dict[str, np.ndarray]:
    # Contact rate is fixed to 1, so the fitted beta is the effective beta*r.
    beta, sigma, gamma = (float(params[0]), float(params[1]),
                          float(params[2]))
    model = SEIRModel({"N": N, "beta": beta, "sigma": sigma, "gamma": gamma,
                       "r": 1.0, "S0": None, "E0": E0, "I0": I0, "R0": R0,
                       "days": days, "dt": FIT_DT})
    return model.run_simulation()


def _fit_least_squares(residual, starts, lower: np.ndarray,
                       upper: np.ndarray):
    """Multi-start bounded least squares; returns the best result."""
    best = None
    margin = 1e-8
    for x0 in starts:
        start = np.clip(np.asarray(x0, float), lower + margin, upper - margin)
        try:
            res = least_squares(residual, start, bounds=(lower, upper),
                                method="trf")
        except (ValueError, FloatingPointError, np.linalg.LinAlgError) as exc:
            logger.warning("Least-squares start %s failed: %s", x0, exc)
            continue
        if best is None or res.cost < best.cost:
            best = res
    if best is None:
        raise RuntimeError("All least-squares starts failed")
    return best


def _powell_crosscheck(residual, x0: np.ndarray, lower: np.ndarray,
                       upper: np.ndarray) -> Tuple[np.ndarray, float]:
    """Independent Powell minimisation of the sum of squared residuals."""

    def objective(p: np.ndarray) -> float:
        r = residual(p)
        return float(np.dot(r, r))

    res = minimize(objective, x0, method="Powell",
                   bounds=list(zip(lower, upper)),
                   options={"maxiter": 2000, "xtol": 1e-6, "ftol": 1e-10})
    return np.asarray(res.x, float), float(res.fun)


def _std_errors(res, n_params: int) -> np.ndarray:
    """Standard errors of the fitted parameters from the Jacobian."""
    try:
        dof = max(res.fun.size - n_params, 1)
        s2 = 2.0 * res.cost / dof
        cov = np.linalg.pinv(res.jac.T @ res.jac) * s2
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except (np.linalg.LinAlgError, ValueError):
        return np.full(n_params, np.nan)


def _failed(model: str, message: str) -> Dict[str, Any]:
    return {"model": model, "success": False, "message": message}


def estimate_sir(I_obs: Sequence[float], R_obs: Sequence[float],
                 N: float) -> Dict[str, Any]:
    """Fit beta and gamma of the SIR model to observed I and R series.

    The first observation initialises I0 and R0; S0 = N - I0 - R0.
    """
    I_obs = np.asarray(I_obs, dtype=float)
    R_obs = np.asarray(R_obs, dtype=float)
    if I_obs.size < 3 or I_obs.size != R_obs.size:
        return _failed("SIR", "need at least 3 aligned observations")
    days = I_obs.size - 1
    I0, R0 = float(I_obs[0]), float(R_obs[0])
    s_i, s_r = _scale(I_obs), _scale(R_obs)

    def residual(p: np.ndarray) -> np.ndarray:
        try:
            sim = _simulate_sir(p, N, I0, R0, days)
        except ValueError:
            return np.full(2 * days, 1e3)
        return np.concatenate([(sim["I"][1:] - I_obs[1:]) / s_i,
                               (sim["R"][1:] - R_obs[1:]) / s_r])

    lower = np.array([0.0, 0.0])
    upper = np.array([2.0, 1.0])
    starts = [(0.3, 0.1), (0.5, 0.2), (0.2, 0.05)]
    try:
        best = _fit_least_squares(residual, starts, lower, upper)
    except RuntimeError as exc:
        return _failed("SIR", str(exc))

    powell_x, powell_sse = _powell_crosscheck(residual, best.x, lower, upper)
    se = _std_errors(best, 2)
    beta, gamma = float(best.x[0]), float(best.x[1])
    sim = _simulate_sir(best.x, N, I0, R0, days)
    mse_i, mae_i = _errors(sim["I"], I_obs)
    mse_r, mae_r = _errors(sim["R"], R_obs)
    return {
        "model": "SIR", "success": bool(best.success), "message": best.message,
        "beta": beta, "beta_se": float(se[0]),
        "gamma": gamma, "gamma_se": float(se[1]),
        "R0": beta / gamma if gamma > 0 else math.inf,
        "mse_I": mse_i, "mae_I": mae_i, "mse_R": mse_r, "mae_R": mae_r,
        "cost": float(best.cost), "n_obs": int(I_obs.size),
        "powell_beta": float(powell_x[0]), "powell_gamma": float(powell_x[1]),
        "powell_sse": powell_sse,
    }


def estimate_seir(E_obs: Sequence[float], I_obs: Sequence[float],
                  R_obs: Sequence[float], N: float) -> Dict[str, Any]:
    """Fit beta (effective, contact rate 1), sigma and gamma of the SEIR model."""
    E_obs = np.asarray(E_obs, dtype=float)
    I_obs = np.asarray(I_obs, dtype=float)
    R_obs = np.asarray(R_obs, dtype=float)
    if I_obs.size < 3 or not (E_obs.size == I_obs.size == R_obs.size):
        return _failed("SEIR", "need at least 3 aligned observations")
    days = I_obs.size - 1
    E0, I0, R0 = float(E_obs[0]), float(I_obs[0]), float(R_obs[0])
    s_e, s_i, s_r = _scale(E_obs), _scale(I_obs), _scale(R_obs)

    def residual(p: np.ndarray) -> np.ndarray:
        try:
            sim = _simulate_seir(p, N, E0, I0, R0, days)
        except ValueError:
            return np.full(3 * days, 1e3)
        return np.concatenate([(sim["E"][1:] - E_obs[1:]) / s_e,
                               (sim["I"][1:] - I_obs[1:]) / s_i,
                               (sim["R"][1:] - R_obs[1:]) / s_r])

    lower = np.array([0.0, 1e-3, 0.0])
    upper = np.array([2.0, 1.0, 1.0])
    starts = [(0.3, 0.2, 0.1), (0.6, 0.5, 0.05), (0.2, 0.1, 0.1)]
    try:
        best = _fit_least_squares(residual, starts, lower, upper)
    except RuntimeError as exc:
        return _failed("SEIR", str(exc))

    powell_x, powell_sse = _powell_crosscheck(residual, best.x, lower, upper)
    se = _std_errors(best, 3)
    beta, sigma, gamma = (float(best.x[0]), float(best.x[1]),
                          float(best.x[2]))
    sim = _simulate_seir(best.x, N, E0, I0, R0, days)
    mse_e, mae_e = _errors(sim["E"], E_obs)
    mse_i, mae_i = _errors(sim["I"], I_obs)
    mse_r, mae_r = _errors(sim["R"], R_obs)
    return {
        "model": "SEIR", "success": bool(best.success),
        "message": best.message,
        "beta": beta, "beta_se": float(se[0]),
        "sigma": sigma, "sigma_se": float(se[1]),
        "gamma": gamma, "gamma_se": float(se[2]),
        "R0": beta / gamma if gamma > 0 else math.inf,
        "mse_E": mse_e, "mae_E": mae_e, "mse_I": mse_i, "mae_I": mae_i,
        "mse_R": mse_r, "mae_R": mae_r,
        "cost": float(best.cost), "n_obs": int(I_obs.size),
        "powell_beta": float(powell_x[0]), "powell_sigma": float(powell_x[1]),
        "powell_gamma": float(powell_x[2]), "powell_sse": powell_sse,
    }


def predict_sir(fit: Dict[str, Any], I0: float, R0: float, N: float,
                days: int) -> Dict[str, np.ndarray]:
    """Simulate the fitted SIR model from the given initial state."""
    return _simulate_sir([fit["beta"], fit["gamma"]], N, I0, R0, days)


def predict_seir(fit: Dict[str, Any], E0: float, I0: float, R0: float,
                 N: float, days: int) -> Dict[str, np.ndarray]:
    """Simulate the fitted SEIR model from the given initial state."""
    return _simulate_seir([fit["beta"], fit["sigma"], fit["gamma"]], N,
                          E0, I0, R0, days)


def _fmt(value: Any) -> str:
    """Format numbers for reports; handles inf/nan."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if math.isnan(number):
        return "nan"
    if math.isinf(number):
        return "inf"
    return f"{number:.6g}"


def _fit_lines(fit: Dict[str, Any]) -> list:
    if not fit.get("success", False) and "beta" not in fit:
        return [f"{fit['model']} fit FAILED: {fit.get('message', '')}"]
    lines = [f"{fit['model']} model (observations used: {fit['n_obs']})"]
    names = ["beta", "sigma", "gamma"] if fit["model"] == "SEIR" else [
        "beta", "gamma"]
    for name in names:
        lines.append(f"  {name} = {_fmt(fit[name])} +/- {_fmt(fit[name + '_se'])}"
                     "  (standard error)")
    lines.append(f"  R0 (beta/gamma{'*r with r=1' if fit['model'] == 'SEIR' else ''})"
                 f" = {_fmt(fit['R0'])}")
    for key in ("mse_I", "mae_I", "mse_R", "mae_R") + (
            ("mse_E", "mae_E") if fit["model"] == "SEIR" else ()):
        lines.append(f"  {key} = {_fmt(fit[key])}")
    lines.append(f"  optimiser: least_squares success={fit['success']}, "
                 f"cost={_fmt(fit['cost'])}")
    powell = [f"{n}={_fmt(fit['powell_' + n])}" for n in names]
    lines.append(f"  cross-check (Powell): {', '.join(powell)}, "
                 f"SSE={_fmt(fit['powell_sse'])}")
    return lines


def write_estimation_report(path: Union[str, Path], sir_fit: Dict[str, Any],
                            seir_fit: Dict[str, Any], split: int,
                            total: int) -> Path:
    """Write fitted parameter values, standard errors and errors to a text file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Parameter estimation results",
        f"Training window: days 0 to {split - 1} of {total} observations "
        f"(out-of-sample days {split} to {total - 1} are used in "
        "model_comparison.txt)",
        "Parameter errors are reported as standard errors from the Jacobian.",
        "",
    ]
    lines += _fit_lines(sir_fit) + [""]
    lines += _fit_lines(seir_fit)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
