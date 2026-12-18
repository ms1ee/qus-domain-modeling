"""Parameter estimation for SI, SIR and SEIR models fitted to observed data.

Estimation is done by bounded nonlinear least squares (scipy.optimize.least_squares)
on normalised residuals. Standard errors come from the Jacobian at the optimum:
cov = s^2 (J^T J)^+ with s^2 the residual variance.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Sequence, Union

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

logger = logging.getLogger(__name__)


def _si_rhs(t, y, beta_eff, N):
    susceptible, infectious = y
    new = beta_eff * susceptible * infectious / N
    return [-new, new]


def _sir_rhs(t, y, beta, gamma, N):
    susceptible, infectious, _ = y
    new = beta * susceptible * infectious / N
    return [-new, new - gamma * infectious, gamma * infectious]


def _seir_rhs(t, y, beta_eff, sigma, gamma, N):
    susceptible, exposed, infectious, _ = y
    new = beta_eff * susceptible * infectious / N
    return [-new, new - sigma * exposed, sigma * exposed - gamma * infectious,
            gamma * infectious]


def _integrate(rhs: Callable, y0: Sequence[float], t: np.ndarray, args: tuple) -> np.ndarray:
    """Integrate an ODE on the sample times ``t``; raises RuntimeError on failure."""
    sol = solve_ivp(rhs, (float(t[0]), float(t[-1])), y0, t_eval=t, args=args,
                    method="LSODA", rtol=1e-6, atol=1e-8)
    if not sol.success or sol.y.shape[1] != len(t):
        raise RuntimeError(f"integration failed: {sol.message}")
    return sol.y


def simulate_si(t: np.ndarray, beta_eff: float, N: float, I0: float) -> Dict[str, np.ndarray]:
    """SI trajectories with effective contact rate beta_eff = beta * r."""
    y = _integrate(_si_rhs, [N - I0, I0], t, (beta_eff, N))
    return {"S": y[0], "I": y[1]}


def simulate_sir(t: np.ndarray, beta: float, gamma: float, N: float,
                 I0: float, R0: float) -> Dict[str, np.ndarray]:
    """SIR trajectories on the sample times ``t``."""
    y = _integrate(_sir_rhs, [N - I0 - R0, I0, R0], t, (beta, gamma, N))
    return {"S": y[0], "I": y[1], "R": y[2]}


def simulate_seir(t: np.ndarray, beta_eff: float, sigma: float, gamma: float, N: float,
                  E0: float, I0: float, R0: float) -> Dict[str, np.ndarray]:
    """SEIR trajectories on the sample times ``t``."""
    y = _integrate(_seir_rhs, [N - E0 - I0 - R0, E0, I0, R0], t,
                   (beta_eff, sigma, gamma, N))
    return {"S": y[0], "E": y[1], "I": y[2], "R": y[3]}


def _failure(names: Sequence[str], message: str) -> Dict[str, Any]:
    """Result structure used when a fit cannot be completed."""
    nan = float("nan")
    return {"parameters": {n: nan for n in names}, "std_errors": {n: nan for n in names},
            "rmse": {}, "mae": {}, "cost": nan, "n_observations": 0,
            "success": False, "message": message, "derived": {}}


def _fit(predict: Callable[[np.ndarray], List[np.ndarray]], x0: Sequence[float],
         lower: Sequence[float], upper: Sequence[float], names: Sequence[str],
         observed: Sequence[np.ndarray], series_names: Sequence[str]) -> Dict[str, Any]:
    """Generic bounded least-squares fit of several observed series."""
    observed = [np.asarray(o, dtype=float) for o in observed]
    scales = [max(float(np.nanmax(np.abs(o))), 1.0) for o in observed]
    n_obs = int(sum(o.size for o in observed))
    penalty = 1e3

    def residuals(p: np.ndarray) -> np.ndarray:
        try:
            preds = predict(p)
            parts = [(np.asarray(pr, dtype=float) - o) / s
                     for pr, o, s in zip(preds, observed, scales)]
            res = np.concatenate(parts)
        except (RuntimeError, ValueError, FloatingPointError):
            return np.full(n_obs, penalty)
        return np.nan_to_num(res, nan=penalty, posinf=penalty, neginf=-penalty)

    solution = least_squares(residuals, np.asarray(x0, dtype=float),
                             bounds=(np.asarray(lower, float), np.asarray(upper, float)))
    preds = [np.asarray(p, dtype=float) for p in predict(solution.x)]
    dof = max(n_obs - len(solution.x), 1)
    s2 = float(np.sum(solution.fun ** 2)) / dof
    try:
        cov = np.linalg.pinv(solution.jac.T @ solution.jac) * s2
        std = np.sqrt(np.abs(np.diag(cov)))
    except np.linalg.LinAlgError:
        std = np.full(len(solution.x), np.nan)
    rmse = {name: float(np.sqrt(np.mean((p - o) ** 2)))
            for name, p, o in zip(series_names, preds, observed)}
    mae = {name: float(np.mean(np.abs(p - o)))
           for name, p, o in zip(series_names, preds, observed)}
    return {
        "parameters": {n: float(v) for n, v in zip(names, solution.x)},
        "std_errors": {n: float(s) for n, s in zip(names, std)},
        "rmse": rmse,
        "mae": mae,
        "cost": float(solution.cost),
        "n_observations": n_obs,
        "success": bool(solution.success),
        "message": str(solution.message),
        "derived": {},
    }


def fit_si(t: np.ndarray, I_obs: np.ndarray, N: float, I0: float) -> Dict[str, Any]:
    """Fit the effective contact rate beta_eff = beta * r of the SI model to I(t)."""
    names = ["beta_eff"]
    try:
        result = _fit(lambda p: [simulate_si(t, p[0], N, I0)["I"]],
                      x0=[0.01], lower=[1e-8], upper=[10.0], names=names,
                      observed=[I_obs], series_names=["I"])
    except (RuntimeError, ValueError, np.linalg.LinAlgError) as exc:
        logger.error("SI fit failed: %s", exc)
        return _failure(names, str(exc))
    return result


def fit_sir(t: np.ndarray, I_obs: np.ndarray, R_obs: np.ndarray, N: float,
            I0: float, R0: float) -> Dict[str, Any]:
    """Fit beta and gamma of the SIR model to I(t) and R(t)."""
    names = ["beta", "gamma"]
    try:
        result = _fit(lambda p: [simulate_sir(t, p[0], p[1], N, I0, R0)[k]
                                 for k in ("I", "R")],
                      x0=[0.2, 0.1], lower=[1e-6, 1e-6], upper=[5.0, 5.0], names=names,
                      observed=[I_obs, R_obs], series_names=["I", "R"])
    except (RuntimeError, ValueError, np.linalg.LinAlgError) as exc:
        logger.error("SIR fit failed: %s", exc)
        return _failure(names, str(exc))
    beta, gamma = result["parameters"]["beta"], result["parameters"]["gamma"]
    result["derived"] = {"R0_basic": beta / gamma if gamma > 0 else float("nan")}
    return result


def fit_seir(t: np.ndarray, E_obs: np.ndarray, I_obs: np.ndarray, R_obs: np.ndarray,
             N: float, E0: float, I0: float, R0: float) -> Dict[str, Any]:
    """Fit the effective contact rate beta_eff = beta * r, sigma and gamma of SEIR.

    The exposed series is a proxy derived in data preprocessing; the fit uses
    E(t), I(t) and R(t) jointly.
    """
    names = ["beta_eff", "sigma", "gamma"]
    try:
        result = _fit(lambda p: [simulate_seir(t, p[0], p[1], p[2], N, E0, I0, R0)[k]
                                 for k in ("E", "I", "R")],
                      x0=[0.3, 0.2, 0.1], lower=[1e-6, 1e-3, 1e-3],
                      upper=[10.0, 5.0, 5.0], names=names,
                      observed=[E_obs, I_obs, R_obs], series_names=["E", "I", "R"])
    except (RuntimeError, ValueError, np.linalg.LinAlgError) as exc:
        logger.error("SEIR fit failed: %s", exc)
        return _failure(names, str(exc))
    beta_eff = result["parameters"]["beta_eff"]
    gamma = result["parameters"]["gamma"]
    result["derived"] = {"R0_basic": beta_eff / gamma if gamma > 0 else float("nan")}
    return result


def write_estimation_report(path: Union[str, Path],
                            fits: Mapping[str, Mapping[str, Any]]) -> Path:
    """Write fitted parameters, standard errors and error metrics to a text file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Parameter estimation results", "=" * 40]
    for model, fit in fits.items():
        lines.append("")
        lines.append(f"Model: {model}")
        lines.append(f"  success: {fit.get('success')}  message: {fit.get('message')}")
        lines.append(f"  observations: {fit.get('n_observations')}")
        for name, value in fit.get("parameters", {}).items():
            error = fit.get("std_errors", {}).get(name, float("nan"))
            lines.append(f"  {name} = {value:.6g} +/- {error:.3g}")
        for name, value in fit.get("derived", {}).items():
            lines.append(f"  {name} = {value:.6g}")
        for name, value in fit.get("rmse", {}).items():
            lines.append(f"  RMSE({name}) = {value:.6g}")
        for name, value in fit.get("mae", {}).items():
            lines.append(f"  MAE({name}) = {value:.6g}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    logger.info("Parameter estimation report written to %s", path)
    return path
