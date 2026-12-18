"""Parameter estimation for SIR and SEIR models fitted to processed data."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares, minimize

logger = logging.getLogger(__name__)

FAILURE_PENALTY = 1e3


# ---------------------------------------------------------------------------
# Forward simulation helpers
# ---------------------------------------------------------------------------
def _sir_rhs(t, y, beta, gamma, population):
    S, I, R = y
    new_cases = beta * S * I / population
    return [-new_cases, new_cases - gamma * I, gamma * I]


def _seir_rhs(t, y, beta, sigma, gamma, population):
    S, E, I, R = y
    new_exposed = beta * S * I / population
    return [-new_exposed, new_exposed - sigma * E, sigma * E - gamma * I, gamma * I]


def _simulate(rhs: Callable, args: tuple, y0: Sequence[float], n_points: int,
              names: Sequence[str]) -> Optional[Dict[str, np.ndarray]]:
    """Integrate an ODE system sampled at days 0..n_points-1; None on failure."""
    if n_points < 2:
        raise ValueError("at least two observations are required for simulation")
    t_eval = np.arange(n_points, dtype=float)
    try:
        sol = solve_ivp(rhs, (0.0, t_eval[-1]), list(y0), args=args, t_eval=t_eval,
                        method="LSODA", rtol=1e-8, atol=1e-8)
    except (ValueError, FloatingPointError, ZeroDivisionError) as exc:
        logger.debug("simulation failed: %s", exc)
        return None
    if not sol.success or sol.y.shape[1] != n_points:
        return None
    return {name: sol.y[i] for i, name in enumerate(names)}


def simulate_sir(beta: float, gamma: float, population: float, S0: float, I0: float,
                 R0: float, n_points: int) -> Optional[Dict[str, np.ndarray]]:
    """Simulate SIR; returns dict with S, I, R arrays or None if integration fails."""
    return _simulate(_sir_rhs, (beta, gamma, population), [S0, I0, R0], n_points,
                     ("S", "I", "R"))


def simulate_seir(beta: float, sigma: float, gamma: float, population: float, S0: float,
                  E0: float, I0: float, R0: float, n_points: int) -> Optional[Dict[str, np.ndarray]]:
    """Simulate SEIR; returns dict with S, E, I, R arrays or None if integration fails."""
    return _simulate(_seir_rhs, (beta, sigma, gamma, population), [S0, E0, I0, R0],
                     n_points, ("S", "E", "I", "R"))


# ---------------------------------------------------------------------------
# Residuals, optimisation and uncertainty
# ---------------------------------------------------------------------------
def _residuals(sim: Optional[Dict[str, np.ndarray]], data: Dict[str, np.ndarray],
               fields: Sequence[str]) -> np.ndarray:
    """Scaled residuals (model - data) per field, concatenated."""
    parts = []
    for field in fields:
        observed = np.asarray(data[field], dtype=float)
        if sim is None:
            parts.append(np.full(observed.size, FAILURE_PENALTY))
            continue
        scale = max(float(np.max(np.abs(observed))), 1.0)
        residual = (sim[field] - observed) / scale
        parts.append(np.where(np.isfinite(residual), residual, FAILURE_PENALTY))
    return np.concatenate(parts)


def _optimise(residual_fn: Callable[[np.ndarray], np.ndarray], guesses: Sequence[Sequence[float]],
              lower: np.ndarray, upper: np.ndarray) -> Tuple[np.ndarray, float, str]:
    """Multi-start least squares followed by a Nelder-Mead refinement."""
    best_x, best_cost = None, np.inf
    for x0 in guesses:
        start = np.clip(np.asarray(x0, dtype=float), lower + 1e-9, upper - 1e-9)
        try:
            res = least_squares(residual_fn, start, bounds=(lower, upper), method="trf")
        except (ValueError, np.linalg.LinAlgError) as exc:
            logger.warning("least_squares failed from %s: %s", start, exc)
            continue
        cost = float(np.sum(res.fun ** 2))
        if cost < best_cost:
            best_x, best_cost = res.x, cost
    if best_x is None:
        raise RuntimeError("parameter optimisation failed for all initial guesses")
    algorithm = "least_squares (trf), multi-start"
    nm = minimize(lambda p: float(np.sum(residual_fn(p) ** 2)), best_x, method="Nelder-Mead",
                  bounds=list(zip(lower, upper)),
                  options={"maxiter": 2000, "xatol": 1e-8, "fatol": 1e-12})
    if np.isfinite(nm.fun) and nm.fun < best_cost:
        best_x, best_cost = nm.x, float(nm.fun)
        algorithm += " + Nelder-Mead refinement"
    return np.asarray(best_x, dtype=float), best_cost, algorithm


def _standard_errors(residual_fn: Callable[[np.ndarray], np.ndarray],
                     params: np.ndarray) -> np.ndarray:
    """Standard errors from the finite-difference Jacobian: sqrt(diag(s2 (J'J)^-1))."""
    base = residual_fn(params)
    n_obs, n_par = base.size, params.size
    jac = np.zeros((n_obs, n_par))
    for i in range(n_par):
        step = 1e-6 * max(abs(params[i]), 1e-3)
        plus, minus = params.copy(), params.copy()
        plus[i] += step
        minus[i] -= step
        jac[:, i] = (residual_fn(plus) - residual_fn(minus)) / (2.0 * step)
    dof = max(n_obs - n_par, 1)
    s2 = float(np.sum(base ** 2)) / dof
    try:
        cov = s2 * np.linalg.pinv(jac.T @ jac)
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        return np.full(n_par, np.nan)


def _error_metrics(sim: Optional[Dict[str, np.ndarray]], data: Dict[str, np.ndarray],
                   field: str) -> Dict[str, float]:
    observed = np.asarray(data[field], dtype=float)
    if sim is None:
        return {"rmse": np.nan, "mae": np.nan, "nrmse": np.nan}
    err = sim[field] - observed
    rmse = float(np.sqrt(np.mean(err ** 2)))
    scale = max(float(np.max(np.abs(observed))), 1.0)
    return {"rmse": rmse, "mae": float(np.mean(np.abs(err))), "nrmse": rmse / scale}


# ---------------------------------------------------------------------------
# Public fitting API
# ---------------------------------------------------------------------------
def fit_sir(data: Dict[str, np.ndarray], population: float,
            guesses: Optional[Sequence[Sequence[float]]] = None) -> Dict[str, Any]:
    """Estimate beta and gamma of the SIR model from I and R observations."""
    I_obs = np.asarray(data["I"], dtype=float)
    R_obs = np.asarray(data["R"], dtype=float)
    n_points = len(I_obs)
    I0, R0 = float(I_obs[0]), float(R_obs[0])
    S0 = float(population) - I0 - R0
    if S0 < 0:
        raise ValueError("initial infected + recovered exceed the population")

    def model(p):
        return simulate_sir(p[0], p[1], population, S0, I0, R0, n_points)

    def residual(p):
        return _residuals(model(p), data, ("I", "R"))

    guesses = guesses or [(0.1, 0.05), (0.3, 0.1), (0.8, 0.2), (0.05, 0.2)]
    lower = np.array([1e-6, 1e-6])
    upper = np.array([5.0, 5.0])
    params, cost, algorithm = _optimise(residual, guesses, lower, upper)
    se = _standard_errors(residual, params)
    sim = model(params)
    m_i = _error_metrics(sim, data, "I")
    m_r = _error_metrics(sim, data, "R")
    beta, gamma = float(params[0]), float(params[1])
    return {
        "model": "SIR",
        "parameters": {"beta": beta, "gamma": gamma},
        "standard_errors": {"beta": float(se[0]), "gamma": float(se[1])},
        "R0": beta / gamma if gamma > 0 else float("nan"),
        "initial_conditions": {"S0": S0, "I0": I0, "R0": R0},
        "sse": cost,
        "rmse_I": m_i["rmse"], "mae_I": m_i["mae"], "nrmse_I": m_i["nrmse"],
        "rmse_R": m_r["rmse"], "mae_R": m_r["mae"],
        "n_observations": n_points,
        "algorithm": algorithm,
        "simulated": sim,
    }


def fit_seir(data: Dict[str, np.ndarray], population: float,
             guesses: Optional[Sequence[Sequence[float]]] = None) -> Dict[str, Any]:
    """Estimate beta, sigma and gamma of the SEIR model from I and R observations."""
    I_obs = np.asarray(data["I"], dtype=float)
    R_obs = np.asarray(data["R"], dtype=float)
    E_obs = np.asarray(data.get("E", np.zeros_like(I_obs)), dtype=float)
    n_points = len(I_obs)
    E0, I0, R0 = float(E_obs[0]), float(I_obs[0]), float(R_obs[0])
    S0 = float(population) - E0 - I0 - R0
    if S0 < 0:
        raise ValueError("initial exposed + infected + recovered exceed the population")

    def model(p):
        return simulate_seir(p[0], p[1], p[2], population, S0, E0, I0, R0, n_points)

    def residual(p):
        return _residuals(model(p), data, ("I", "R"))

    guesses = guesses or [(0.3, 0.2, 0.1), (0.8, 0.3, 0.2), (0.2, 0.1, 0.05)]
    lower = np.array([1e-6, 1e-6, 1e-6])
    upper = np.array([5.0, 5.0, 5.0])
    params, cost, algorithm = _optimise(residual, guesses, lower, upper)
    se = _standard_errors(residual, params)
    sim = model(params)
    m_i = _error_metrics(sim, data, "I")
    m_r = _error_metrics(sim, data, "R")
    beta, sigma, gamma = float(params[0]), float(params[1]), float(params[2])
    return {
        "model": "SEIR",
        "parameters": {"beta": beta, "sigma": sigma, "gamma": gamma},
        "standard_errors": {"beta": float(se[0]), "sigma": float(se[1]), "gamma": float(se[2])},
        "R0": beta / gamma if gamma > 0 else float("nan"),
        "initial_conditions": {"S0": S0, "E0": E0, "I0": I0, "R0": R0},
        "sse": cost,
        "rmse_I": m_i["rmse"], "mae_I": m_i["mae"], "nrmse_I": m_i["nrmse"],
        "rmse_R": m_r["rmse"], "mae_R": m_r["mae"],
        "n_observations": n_points,
        "algorithm": algorithm,
        "simulated": sim,
    }


def write_estimation_report(results: Sequence[Dict[str, Any]], path, population: float,
                            source: str = "") -> Path:
    """Write fitted parameters, standard errors and error metrics to a text file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Parameter estimation results (Hubei Province COVID-19 data)",
        "=" * 62,
        f"Data source: {source}",
        f"Population N: {population:,.0f}",
        "",
    ]
    for res in results:
        lines.append(f"Model: {res['model']}")
        for name, value in res["parameters"].items():
            se = res["standard_errors"][name]
            lines.append(f"  {name} = {value:.6f} +/- {se:.6f} (standard error)")
        lines.append(f"  R0 (beta/gamma) = {res['R0']:.4f}")
        ic = ", ".join(f"{k}={v:.1f}" for k, v in res["initial_conditions"].items())
        lines.append(f"  Initial conditions: {ic}")
        lines.append(f"  SSE (scaled residuals) = {res['sse']:.6g}")
        lines.append(f"  RMSE(I) = {res['rmse_I']:.4f}, MAE(I) = {res['mae_I']:.4f}, "
                     f"NRMSE(I) = {res['nrmse_I']:.4f}")
        lines.append(f"  RMSE(R) = {res['rmse_R']:.4f}, MAE(R) = {res['mae_R']:.4f}")
        lines.append(f"  Observations = {res['n_observations']}, algorithm = {res['algorithm']}")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
