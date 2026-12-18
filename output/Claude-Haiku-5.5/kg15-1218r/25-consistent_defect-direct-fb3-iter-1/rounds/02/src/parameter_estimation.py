"""Parameter estimation for the SIR and SEIR models fitted to processed data.

Algorithm: multi-start bounded least squares (scipy trf), refined with Nelder-Mead,
followed by a final least-squares polish that provides the Jacobian for standard errors.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares, minimize

logger = logging.getLogger(__name__)


def _simulate(rhs: Callable, y0: Sequence[float], t_eval: np.ndarray) -> Optional[np.ndarray]:
    """Integrate an ODE on t_eval; return None when the solver fails."""
    try:
        sol = solve_ivp(rhs, (t_eval[0], t_eval[-1]), y0, t_eval=t_eval,
                        method="LSODA", rtol=1e-6, atol=1e-3)
    except Exception:  # pragma: no cover - solver robustness guard
        return None
    if not sol.success or sol.y.shape[1] != len(t_eval):
        return None
    return sol.y


def _fit(model_name: str, param_names: Sequence[str], sim_fn: Callable,
         observed: Dict[str, np.ndarray], starts: Sequence[Sequence[float]],
         lower: np.ndarray, upper: np.ndarray) -> dict:
    """Generic estimation routine shared by SIR and SEIR fits."""
    keys = list(observed)
    scales = {k: max(float(np.max(np.abs(observed[k]))), 1.0) for k in keys}
    n_obs = sum(len(observed[k]) for k in keys)

    def residuals(p: np.ndarray) -> np.ndarray:
        pred = sim_fn(p)
        if pred is None:
            return np.full(n_obs, 1e3)
        return np.concatenate([(pred[k] - observed[k]) / scales[k] for k in keys])

    # Stage 1: multi-start bounded least squares.
    best = None
    for x0 in starts:
        res = least_squares(residuals, np.asarray(x0, float), bounds=(lower, upper))
        if best is None or res.cost < best.cost:
            best = res

    # Stage 2: derivative-free Nelder-Mead refinement with bounds enforced by clipping.
    def objective(p: np.ndarray) -> float:
        return float(np.sum(residuals(np.clip(p, lower, upper)) ** 2))

    nm = minimize(objective, best.x, method="Nelder-Mead",
                  options={"maxiter": 2000, "xatol": 1e-8, "fatol": 1e-12})
    nm_x = np.clip(nm.x, lower, upper)
    candidates = [best.x, nm_x]
    x_start = min(candidates, key=lambda x: float(np.sum(residuals(x) ** 2)))

    # Stage 3: final polish, giving the Jacobian needed for standard errors.
    final = least_squares(residuals, x_start, bounds=(lower, upper))
    params = final.x
    pred = sim_fn(params)
    dof = max(n_obs - len(params), 1)
    s2 = float(np.sum(final.fun ** 2)) / dof
    try:
        cov = np.linalg.pinv(final.jac.T @ final.jac) * s2
        std_errors = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:  # pragma: no cover
        std_errors = np.full(len(params), np.nan)

    rmse, mae = {}, {}
    for k in keys:
        if pred is None:
            rmse[k], mae[k] = float("nan"), float("nan")
            continue
        diff = pred[k] - observed[k]
        rmse[k] = float(np.sqrt(np.mean(diff ** 2)))
        mae[k] = float(np.mean(np.abs(diff)))

    logger.info("%s fit: %s", model_name,
                ", ".join(f"{n}={v:.6g}" for n, v in zip(param_names, params)))
    return {
        "model": model_name,
        "parameters": {n: float(v) for n, v in zip(param_names, params)},
        "std_errors": {n: float(e) for n, e in zip(param_names, std_errors)},
        "rmse": rmse,
        "mae": mae,
        "cost": float(final.cost),
        "converged": bool(final.success),
        "method": "multi-start least_squares + Nelder-Mead + least_squares polish",
        "predictions": pred if pred is not None else {k: np.full(len(observed[k]), np.nan)
                                                      for k in keys},
    }


def fit_sir(processed: Dict[str, object]) -> dict:
    """Fit beta and gamma of the SIR model to active cases I and removed R."""
    N = float(processed["N"])
    S = np.asarray(processed["S"], float)
    I = np.asarray(processed["I"], float)
    R = np.asarray(processed["R"], float)
    n = len(I)
    if n < 3:
        raise ValueError("At least three observations are required for SIR fitting")
    t = np.arange(n, dtype=float)
    y0 = [max(S[0], 1.0), max(I[0], 1e-6), max(R[0], 0.0)]

    def sim(p: np.ndarray) -> Optional[Dict[str, np.ndarray]]:
        beta, gamma = p

        def rhs(_, y):
            s, i, _r = y
            new = beta * s * i / N
            return [-new, new - gamma * i, gamma * i]

        y = _simulate(rhs, y0, t)
        if y is None:
            return None
        return {"I": y[1], "R": y[2]}

    result = _fit("SIR", ["beta", "gamma"], sim, {"I": I, "R": R},
                  starts=[(0.1, 0.05), (0.3, 0.1), (0.6, 0.2)],
                  lower=np.array([0.0, 0.0]), upper=np.array([10.0, 5.0]))
    beta, gamma = result["parameters"]["beta"], result["parameters"]["gamma"]
    result["R0"] = beta / gamma if gamma > 0 else float("inf")
    return result


def fit_seir(processed: Dict[str, object]) -> dict:
    """Fit beta, sigma and gamma of the SEIR model to E, I and R (beta is the effective rate)."""
    N = float(processed["N"])
    S = np.asarray(processed["S"], float)
    E = np.asarray(processed["E"], float)
    I = np.asarray(processed["I"], float)
    R = np.asarray(processed["R"], float)
    n = len(I)
    if n < 3:
        raise ValueError("At least three observations are required for SEIR fitting")
    t = np.arange(n, dtype=float)
    y0 = [max(S[0], 1.0), max(E[0], 0.0), max(I[0], 1e-6), max(R[0], 0.0)]

    def sim(p: np.ndarray) -> Optional[Dict[str, np.ndarray]]:
        beta, sigma, gamma = p

        def rhs(_, y):
            s, e, i, _r = y
            new = beta * s * i / N
            return [-new, new - sigma * e, sigma * e - gamma * i, gamma * i]

        y = _simulate(rhs, y0, t)
        if y is None:
            return None
        return {"E": y[1], "I": y[2], "R": y[3]}

    result = _fit("SEIR", ["beta", "sigma", "gamma"], sim,
                  {"E": E, "I": I, "R": R},
                  starts=[(0.3, 0.2, 0.1), (0.6, 0.1, 0.1), (0.2, 0.3, 0.05)],
                  lower=np.array([0.0, 0.0, 0.0]), upper=np.array([10.0, 5.0, 5.0]))
    sigma, gamma = result["parameters"]["sigma"], result["parameters"]["gamma"]
    beta = result["parameters"]["beta"]
    result["R0"] = beta / gamma if gamma > 0 else float("inf")
    result["incubation_period_days"] = 1.0 / sigma if sigma > 0 else float("inf")
    return result


def write_estimation_report(results: Sequence[dict], path) -> None:
    """Write fitted parameters, standard errors, relative errors and fit errors."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Parameter estimation results", "=" * 40]
    for res in results:
        lines.append("")
        lines.append(f"Model: {res['model']}")
        lines.append(f"Method: {res['method']}")
        lines.append(f"Converged: {res['converged']}")
        for name, value in res["parameters"].items():
            err = res["std_errors"][name]
            rel = (abs(err / value) * 100.0) if value != 0 and np.isfinite(err) else float("nan")
            lines.append(f"  {name} = {value:.6f} +/- {err:.6f} (relative error {rel:.2f}%)")
        lines.append(f"  R0 = {res.get('R0', float('nan')):.4f}")
        for series in res["rmse"]:
            lines.append(f"  RMSE({series}) = {res['rmse'][series]:.4f}, "
                         f"MAE({series}) = {res['mae'][series]:.4f}")
    with open(target, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
