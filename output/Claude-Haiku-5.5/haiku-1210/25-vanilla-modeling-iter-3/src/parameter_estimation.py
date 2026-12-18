"""Parameter estimation for the SIR and SEIR models using Hubei COVID-19 data.

Two estimation algorithms are implemented and the candidate with the lowest
sum of squared residuals is kept:
    * least_squares (trust-region reflective, bounded, with standard errors)
    * nelder-mead   (derivative-free simplex on log-parameters)
Residuals are the scaled differences between model and observed active
infections I and removed R.
"""

from __future__ import annotations

import logging
import math
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares, minimize

logger = logging.getLogger(__name__)

DEFAULT_METHODS = ("least_squares", "nelder-mead")
FAILED_RESIDUAL = 1.0e3


def _observed_arrays(processed: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray, float, float]:
    """Extract observed I and R plus the initial I and R values."""
    missing = [col for col in ("S", "E", "I", "R") if col not in processed.columns]
    if missing:
        raise ValueError(f"processed data lacks columns: {missing}")
    if len(processed) < 5:
        raise ValueError("at least 5 observations are required for parameter estimation")
    i_obs = processed["I"].to_numpy(dtype=float)
    r_obs = processed["R"].to_numpy(dtype=float)
    i0 = max(float(i_obs[0]), 1.0)
    r0 = max(float(r_obs[0]), 0.0)
    return i_obs, r_obs, i0, r0


def _solve(rhs: Callable, y0: Sequence[float], t_eval: np.ndarray) -> Optional[np.ndarray]:
    """Integrate an ODE on the observation grid; returns None when the solver fails."""
    try:
        sol = solve_ivp(
            rhs, (t_eval[0], t_eval[-1]), y0, t_eval=t_eval,
            method="LSODA", rtol=1e-6, atol=1e-6,
        )
    except Exception:  # solver exceptions are treated as failed candidates
        return None
    if not sol.success or sol.y.shape[1] != t_eval.size:
        return None
    return sol.y


def _standard_errors(jac: np.ndarray, residual: np.ndarray, n_params: int) -> np.ndarray:
    """Approximate standard errors from the Gauss-Newton covariance estimate."""
    dof = max(residual.size - n_params, 1)
    s2 = float(np.sum(residual ** 2)) / dof
    try:
        cov = np.linalg.pinv(jac.T @ jac) * s2
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        return np.full(n_params, np.nan)


def _fit_model(
    model_name: str,
    simulate: Callable[[np.ndarray], Optional[Tuple[np.ndarray, np.ndarray]]],
    x0: Sequence[float],
    lower: Sequence[float],
    upper: Sequence[float],
    names: Sequence[str],
    i_obs: np.ndarray,
    r_obs: np.ndarray,
    methods: Sequence[str],
) -> Dict[str, object]:
    """Fit a model with every requested method and keep the best candidate."""
    n_obs = i_obs.size
    scale_i = max(float(np.max(np.abs(i_obs))), 1.0)
    scale_r = max(float(np.max(np.abs(r_obs))), 1.0)
    lower_arr = np.asarray(lower, dtype=float)
    upper_arr = np.asarray(upper, dtype=float)
    x0_arr = np.asarray(x0, dtype=float)

    def residual(theta: np.ndarray) -> np.ndarray:
        curves = simulate(theta)
        if curves is None:
            return np.full(2 * n_obs, FAILED_RESIDUAL)
        pred_i, pred_r = curves
        return np.concatenate([(pred_i - i_obs) / scale_i, (pred_r - r_obs) / scale_r])

    candidates: List[Dict[str, object]] = []
    for method in methods:
        try:
            if method == "least_squares":
                res = least_squares(residual, x0_arr, bounds=(lower_arr, upper_arr))
                params = np.asarray(res.x, dtype=float)
                resid = np.asarray(res.fun, dtype=float)
                se = _standard_errors(np.asarray(res.jac, dtype=float), resid, len(x0_arr))
                converged = bool(res.success)
            elif method == "nelder-mead":
                def objective(log_theta: np.ndarray) -> float:
                    theta = np.clip(np.exp(log_theta), lower_arr, upper_arr)
                    return float(np.sum(residual(theta) ** 2))

                res = minimize(
                    objective, np.log(x0_arr), method="Nelder-Mead",
                    options={"maxiter": 4000, "xatol": 1e-8, "fatol": 1e-10},
                )
                params = np.clip(np.exp(res.x), lower_arr, upper_arr)
                resid = residual(params)
                se = np.full(len(x0_arr), np.nan)
                converged = bool(res.success)
            else:
                logger.warning("Unknown estimation method %s skipped", method)
                continue
        except Exception as exc:  # one failing algorithm must not stop the others
            logger.warning("%s failed for %s: %s", method, model_name, exc)
            continue
        cost = float(np.sum(resid ** 2))
        candidates.append({
            "method": method, "params": params, "cost": cost,
            "converged": converged, "se": se,
        })
        logger.info("%s %s: cost=%.4g params=%s", model_name, method, cost, np.round(params, 5))

    if not candidates:
        raise RuntimeError(f"{model_name} parameter estimation failed for every method")
    best = min(candidates, key=lambda item: item["cost"])
    fitted_curves = simulate(best["params"])
    if fitted_curves is not None:
        rmse_i = math.sqrt(float(np.mean((fitted_curves[0] - i_obs) ** 2)))
        rmse_r = math.sqrt(float(np.mean((fitted_curves[1] - r_obs) ** 2)))
    else:
        rmse_i = rmse_r = float("nan")
    return {
        "model": model_name,
        "parameter_names": list(names),
        "parameters": {name: float(v) for name, v in zip(names, best["params"])},
        "standard_errors": {name: float(v) for name, v in zip(names, best["se"])},
        "rmse_I": rmse_i,
        "rmse_R": rmse_r,
        "converged": bool(best["converged"]),
        "method": best["method"],
        "cost": float(best["cost"]),
        "candidates": [
            {"method": c["method"], "cost": c["cost"], "converged": c["converged"]}
            for c in candidates
        ],
    }


def fit_sir(processed: pd.DataFrame, population: float, methods: Sequence[str] = DEFAULT_METHODS) -> Dict[str, object]:
    """Estimate beta and gamma of the SIR model (mass-action form beta*S*I/N)."""
    i_obs, r_obs, i0, r0 = _observed_arrays(processed)
    n_pop = float(population)
    t_eval = np.arange(i_obs.size, dtype=float)
    y0 = [n_pop - i0 - r0, i0, r0]

    def simulate(theta: np.ndarray):
        beta, gamma = float(theta[0]), float(theta[1])

        def rhs(_t, y):
            s, i, _r = y
            infection = beta * s * i / n_pop
            return [-infection, infection - gamma * i, gamma * i]

        sol = _solve(rhs, y0, t_eval)
        if sol is None:
            return None
        return sol[1], sol[2]

    result = _fit_model(
        "SIR", simulate, x0=[0.3, 0.1], lower=[1e-4, 1e-4], upper=[10.0, 5.0],
        names=("beta", "gamma"), i_obs=i_obs, r_obs=r_obs, methods=methods,
    )
    beta = result["parameters"]["beta"]
    gamma = result["parameters"]["gamma"]
    result["basic_reproduction_number"] = beta / gamma if gamma > 0 else float("nan")
    result["fixed_parameters"] = {"N": n_pop}
    return result


def fit_seir(
    processed: pd.DataFrame,
    population: float,
    contact_rate: float = 20.0,
    methods: Sequence[str] = DEFAULT_METHODS,
) -> Dict[str, object]:
    """Estimate beta, sigma and gamma of the SEIR model with contact rate fixed.

    The force of infection is beta * contact_rate * S * I / N.
    """
    i_obs, r_obs, i0, r0 = _observed_arrays(processed)
    n_pop = float(population)
    r_contact = float(contact_rate)
    t_eval = np.arange(i_obs.size, dtype=float)
    y0 = [n_pop - i0 - r0, 0.0, i0, r0]

    def simulate(theta: np.ndarray):
        beta, sigma, gamma = float(theta[0]), float(theta[1]), float(theta[2])
        coefficient = beta * r_contact

        def rhs(_t, y):
            s, e, i, _r = y
            force = coefficient * s * i / n_pop
            return [-force, force - sigma * e, sigma * e - gamma * i, gamma * i]

        sol = _solve(rhs, y0, t_eval)
        if sol is None:
            return None
        return sol[2], sol[3]

    result = _fit_model(
        "SEIR", simulate, x0=[0.03, 0.1, 0.1], lower=[1e-5, 0.01, 0.01], upper=[5.0, 2.0, 2.0],
        names=("beta", "sigma", "gamma"), i_obs=i_obs, r_obs=r_obs, methods=methods,
    )
    result["fixed_parameters"] = {"N": n_pop, "r": r_contact}
    return result


def write_parameter_estimation(results: Sequence[Dict[str, object]], path) -> Path:
    """Write fitted parameters, standard errors and fit errors to a text file."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Parameter estimation results (Hubei Province COVID-19 data)",
        "=" * 62,
        "Residuals use the observed active infections I and removed R.",
        "",
    ]
    for res in results:
        lines.append(f"Model: {res['model']}")
        lines.append(f"Best method: {res['method']} (converged: {res['converged']})")
        for key, value in res.get("fixed_parameters", {}).items():
            lines.append(f"Fixed parameter: {key} = {value}")
        lines.append(f"{'Parameter':<12}{'Estimate':>14}{'Std. error':>14}")
        for name in res["parameter_names"]:
            estimate = res["parameters"][name]
            error = res["standard_errors"][name]
            error_text = "n/a" if math.isnan(error) else f"{error:.6g}"
            lines.append(f"{name:<12}{estimate:>14.6g}{error_text:>14}")
        if "basic_reproduction_number" in res:
            lines.append(f"Basic reproduction number R0 = beta/gamma: {res['basic_reproduction_number']:.4f}")
        lines.append(f"Fit error RMSE(I): {res['rmse_I']:.4f}")
        lines.append(f"Fit error RMSE(R): {res['rmse_R']:.4f}")
        lines.append(f"Sum of squared scaled residuals: {res['cost']:.6g}")
        lines.append("Candidate algorithms:")
        for cand in res["candidates"]:
            lines.append(
                f"  - {cand['method']}: cost={cand['cost']:.6g}, converged={cand['converged']}"
            )
        lines.append("")
    out.write_text("\n".join(lines), encoding="utf-8")
    return out
