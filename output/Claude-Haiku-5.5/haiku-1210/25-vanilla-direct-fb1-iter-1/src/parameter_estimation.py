"""Parameter estimation for SIR and SEIR models fitted to observed Hubei data."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, List, Sequence, Tuple

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares


def predict_sir_curves(params: Sequence[float], I0: float, R0: float, N: float,
                       time: Sequence[float]) -> Tuple[np.ndarray, np.ndarray]:
    """Return predicted (I, R) at the given times for SIR parameters (beta, gamma)."""
    beta, gamma = float(params[0]), float(params[1])
    t = np.asarray(time, dtype=float)
    S0 = max(N - I0 - R0, 0.0)

    def rhs(_t, y):
        S, I, _R = y
        new = beta * S * I / N
        return [-new, new - gamma * I, gamma * I]

    sol = solve_ivp(rhs, (t[0], t[-1]), [S0, I0, R0], t_eval=t, method="LSODA",
                    rtol=1e-6, atol=1e-8)
    if not sol.success or sol.y.shape[1] != t.size:
        raise RuntimeError(f"SIR integration failed: {sol.message}")
    return sol.y[1], sol.y[2]


def predict_seir_curves(params: Sequence[float], I0: float, R0: float, N: float,
                        time: Sequence[float]) -> Tuple[np.ndarray, np.ndarray]:
    """Return predicted (I, R) for SEIR parameters (beta, sigma, gamma) with E0 = 0."""
    beta, sigma, gamma = float(params[0]), float(params[1]), float(params[2])
    t = np.asarray(time, dtype=float)
    S0 = max(N - I0 - R0, 0.0)

    def rhs(_t, y):
        S, E, I, _R = y
        new = beta * S * I / N
        return [-new, new - sigma * E, sigma * E - gamma * I, gamma * I]

    sol = solve_ivp(rhs, (t[0], t[-1]), [S0, 0.0, I0, R0], t_eval=t, method="LSODA",
                    rtol=1e-6, atol=1e-8)
    if not sol.success or sol.y.shape[1] != t.size:
        raise RuntimeError(f"SEIR integration failed: {sol.message}")
    return sol.y[2], sol.y[3]


def _least_squares_fit(predictor: Callable, theta0, lower, upper,
                       observations: List[np.ndarray], names: List[str]) -> dict:
    """Fit parameters by bounded least squares; return estimates, standard errors and diagnostics."""
    scales = [max(float(np.max(np.abs(obs))), 1.0) for obs in observations]
    n_residuals = sum(len(obs) for obs in observations)

    def residuals(theta):
        try:
            predictions = predictor(theta)
        except RuntimeError:
            return np.full(n_residuals, 1e3)
        return np.concatenate([(p - o) / s for p, o, s in zip(predictions, observations, scales)])

    result = least_squares(residuals, np.asarray(theta0, dtype=float),
                           bounds=(np.asarray(lower, float), np.asarray(upper, float)))
    res = result.fun
    dof = max(res.size - len(names), 1)
    sigma2 = float(res @ res) / dof
    try:
        covariance = np.linalg.pinv(result.jac.T @ result.jac) * sigma2
        std_errors = np.sqrt(np.clip(np.diag(covariance), 0.0, None))
    except (np.linalg.LinAlgError, ValueError):
        std_errors = np.full(len(names), np.nan)
    return {
        "params": {name: float(v) for name, v in zip(names, result.x)},
        "std_errors": {name: float(v) for name, v in zip(names, std_errors)},
        "cost": float(result.cost),
        "success": bool(result.success),
        "message": str(result.message),
        "n_obs": int(n_residuals),
        "theta": result.x.copy(),
    }


def _rmse(pred: np.ndarray, obs: np.ndarray) -> float:
    return float(np.sqrt(np.mean((np.asarray(pred) - np.asarray(obs)) ** 2)))


def fit_sir(time, I_obs, R_obs, N: float) -> dict:
    """Fit beta and gamma of the SIR model to observed infectious and removed counts."""
    t = np.asarray(time, dtype=float)
    I_arr = np.asarray(I_obs, dtype=float)
    R_arr = np.asarray(R_obs, dtype=float)
    if not (len(t) == len(I_arr) == len(R_arr)) or len(t) < 3:
        raise ValueError("fit_sir needs at least 3 aligned observations")
    I0 = max(float(I_arr[0]), 1.0)
    R0 = max(float(R_arr[0]), 0.0)

    def predictor(theta):
        return predict_sir_curves(theta, I0, R0, N, t)

    fit = _least_squares_fit(predictor, [0.1, 0.05], [1e-6, 1e-6], [5.0, 5.0],
                             [I_arr, R_arr], ["beta", "gamma"])
    pred_I, pred_R = predictor(fit["theta"])
    beta, gamma = fit["params"]["beta"], fit["params"]["gamma"]
    fit.update({
        "model": "SIR",
        "R0": beta / gamma if gamma > 0 else float("inf"),
        "rmse_I": _rmse(pred_I, I_arr),
        "rmse_R": _rmse(pred_R, R_arr),
        "predicted_I": pred_I,
        "predicted_R": pred_R,
        "I0": I0,
        "R0_initial": R0,
    })
    return fit


def fit_seir(time, I_obs, R_obs, N: float) -> dict:
    """Fit beta, sigma and gamma of the SEIR model to observed I and R (E0 = 0)."""
    t = np.asarray(time, dtype=float)
    I_arr = np.asarray(I_obs, dtype=float)
    R_arr = np.asarray(R_obs, dtype=float)
    if not (len(t) == len(I_arr) == len(R_arr)) or len(t) < 4:
        raise ValueError("fit_seir needs at least 4 aligned observations")
    I0 = max(float(I_arr[0]), 1.0)
    R0 = max(float(R_arr[0]), 0.0)

    def predictor(theta):
        return predict_seir_curves(theta, I0, R0, N, t)

    fit = _least_squares_fit(predictor, [0.2, 0.2, 0.1], [1e-6, 0.01, 0.01], [5.0, 2.0, 2.0],
                             [I_arr, R_arr], ["beta", "sigma", "gamma"])
    pred_I, pred_R = predictor(fit["theta"])
    beta, gamma = fit["params"]["beta"], fit["params"]["gamma"]
    fit.update({
        "model": "SEIR",
        "R0": beta / gamma if gamma > 0 else float("inf"),
        "rmse_I": _rmse(pred_I, I_arr),
        "rmse_R": _rmse(pred_R, R_arr),
        "predicted_I": pred_I,
        "predicted_R": pred_R,
        "I0": I0,
        "R0_initial": R0,
    })
    return fit


def _format_fit(fit: dict) -> List[str]:
    lines = [f"  optimizer success: {fit['success']} ({fit['message']})",
             f"  number of observations (I and R): {fit['n_obs']}",
             f"  R0 estimate (beta/gamma, contact rate absorbed): {fit['R0']:.4f}",
             f"  RMSE infectious I: {fit['rmse_I']:.2f}",
             f"  RMSE removed R: {fit['rmse_R']:.2f}"]
    for name, value in fit["params"].items():
        error = fit["std_errors"][name]
        lines.append(f"  {name} = {value:.6f} +/- {error:.6f} (standard error)")
    return lines


def write_estimation_report(results: dict, path) -> Path:
    """Write parameter estimation results (values and errors) to a text file."""
    lines = ["Parameter estimation results (Hubei Province COVID-19 data)",
             f"Population N: {results.get('N', float('nan')):.0f}",
             f"Days used: {results.get('n_days', 0)}",
             "Observed series: I = active confirmed cases, R = deaths + recovered",
             ""]
    for key in ("SIR", "SEIR"):
        fit = results.get(key)
        lines.append(f"{key} model")
        if fit is None:
            lines.append("  not available")
        elif fit.get("error"):
            lines.append(f"  fit failed: {fit['error']}")
        else:
            lines += _format_fit(fit)
        lines.append("")
    return _write(Path(path), "\n".join(lines) + "\n")


def _write(path: Path, text: str) -> Path:
    from config import write_text
    return write_text(path, text)
