"""Parameter estimation for SI, SIR and SEIR models fitted to observed data.

Fitting uses bounded nonlinear least squares (scipy.optimize.least_squares)
with ODE solutions from scipy.integrate.solve_ivp. Standard errors come from
the Jacobian at the solution: cov = (J^T J)^+ * s^2, s^2 = RSS / dof.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable, Dict

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

logger = logging.getLogger(__name__)

PENALTY = 1e6


def _simulate_ode(rhs: Callable, y0, n_days: int) -> np.ndarray:
    """Integrate an ODE for integer days 0..n_days; returns array (n_vars, n_days+1)."""
    t_eval = np.arange(n_days + 1, dtype=float)
    sol = solve_ivp(rhs, (0.0, float(n_days)), np.asarray(y0, dtype=float),
                    t_eval=t_eval, method="LSODA", rtol=1e-6, atol=1e-6)
    if not sol.success or sol.y.shape[1] != t_eval.size:
        raise RuntimeError(f"ODE integration failed: {sol.message}")
    return sol.y


def _least_squares_fit(residual_fn: Callable, theta0, lower, upper) -> dict:
    """Bounded least squares with robust residual evaluation and error estimates."""
    theta0 = np.asarray(theta0, dtype=float)
    base_residual = np.asarray(residual_fn(theta0), dtype=float)
    size = base_residual.size

    def safe_residual(theta):
        try:
            resid = np.asarray(residual_fn(theta), dtype=float)
            if not np.all(np.isfinite(resid)):
                raise FloatingPointError("non-finite residuals")
            return resid
        except (RuntimeError, ValueError, FloatingPointError, OverflowError):
            return np.full(size, PENALTY)

    res = least_squares(safe_residual, theta0, bounds=(lower, upper),
                        x_scale="jac", max_nfev=500)
    resid = res.fun
    n_obs, n_par = resid.size, res.x.size
    dof = max(n_obs - n_par, 1)
    sigma2 = float(np.sum(resid ** 2) / dof)
    try:
        cov = np.linalg.pinv(res.jac.T @ res.jac) * sigma2
        std_errors = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        std_errors = np.full(n_par, np.nan)
    return {
        "theta": res.x,
        "std_errors": std_errors,
        "rmse": float(np.sqrt(np.mean(resid ** 2))),
        "mae": float(np.mean(np.abs(resid))),
        "success": bool(res.success),
    }


def fit_si(I_obs, N: float) -> dict:
    """Fit the effective transmission rate beta_eff = beta * r of the SI model."""
    I_obs = np.asarray(I_obs, dtype=float)
    n_days = len(I_obs) - 1
    I0 = max(float(I_obs[0]), 1.0)

    def residual(theta):
        b = float(theta[0])
        sol = _simulate_ode(lambda t, y: np.array([b * y[0] * (N - y[0]) / N]),
                            [I0], n_days)
        return sol[0] - I_obs

    fit = _least_squares_fit(residual, [0.3], [1e-4], [10.0])
    return _format_fit(fit, ["beta_eff"])


def fit_sir(I_obs, R_obs, N: float) -> dict:
    """Fit beta and gamma of the SIR model to infectious and removed counts."""
    I_obs = np.asarray(I_obs, dtype=float)
    R_obs = np.asarray(R_obs, dtype=float)
    n_days = len(I_obs) - 1
    I0 = max(float(I_obs[0]), 1.0)
    R0 = max(float(R_obs[0]), 0.0)
    S0 = N - I0 - R0

    def residual(theta):
        b, g = float(theta[0]), float(theta[1])

        def rhs(t, y):
            S, I, _ = y
            infection = b * S * I / N
            return np.array([-infection, infection - g * I, g * I])

        sol = _simulate_ode(rhs, [S0, I0, R0], n_days)
        return np.concatenate([sol[1] - I_obs, sol[2] - R_obs])

    fit = _least_squares_fit(residual, [0.3, 0.1], [1e-4, 1e-4], [5.0, 5.0])
    return _format_fit(fit, ["beta", "gamma"])


def fit_seir(E_obs, I_obs, R_obs, N: float) -> dict:
    """Fit beta_eff, sigma and gamma of the SEIR model to E, I and R counts."""
    E_obs = np.asarray(E_obs, dtype=float)
    I_obs = np.asarray(I_obs, dtype=float)
    R_obs = np.asarray(R_obs, dtype=float)
    n_days = len(I_obs) - 1
    E0 = max(float(E_obs[0]), 0.0)
    I0 = max(float(I_obs[0]), 1.0)
    R0 = max(float(R_obs[0]), 0.0)
    S0 = N - E0 - I0 - R0

    def residual(theta):
        b, s, g = float(theta[0]), float(theta[1]), float(theta[2])

        def rhs(t, y):
            S, E, I, _ = y
            new_exposed = b * S * I / N
            return np.array([-new_exposed, new_exposed - s * E, s * E - g * I, g * I])

        sol = _simulate_ode(rhs, [S0, E0, I0, R0], n_days)
        return np.concatenate([sol[1] - E_obs, sol[2] - I_obs, sol[3] - R_obs])

    fit = _least_squares_fit(residual, [0.5, 0.2, 0.1],
                             [1e-4, 1e-3, 1e-3], [20.0, 5.0, 5.0])
    return _format_fit(fit, ["beta_eff", "sigma", "gamma"])


def _format_fit(fit: dict, names) -> dict:
    """Convert raw fit output into a JSON-friendly dictionary."""
    return {
        "params": {name: float(v) for name, v in zip(names, fit["theta"])},
        "std_errors": {name: float(v) for name, v in zip(names, fit["std_errors"])},
        "rmse": fit["rmse"],
        "mae": fit["mae"],
        "success": fit["success"],
    }


def estimate_all(observed: Dict[str, np.ndarray], N: float) -> Dict[str, dict]:
    """Fit SI, SIR and SEIR models to observed daily S, E, I, R arrays.

    Failures are recorded in the result under "error" instead of raising.
    """
    estimates: Dict[str, dict] = {}
    runs = {
        "SI": lambda: fit_si(observed["I"], N),
        "SIR": lambda: fit_sir(observed["I"], observed["R"], N),
        "SEIR": lambda: fit_seir(observed["E"], observed["I"], observed["R"], N),
    }
    for name, runner in runs.items():
        try:
            estimates[name] = runner()
            logger.info("%s fit: %s", name, estimates[name]["params"])
        except (RuntimeError, ValueError, np.linalg.LinAlgError) as exc:
            logger.error("%s parameter estimation failed: %s", name, exc)
            estimates[name] = {"error": str(exc)}
    return estimates


def write_estimation_report(estimates: Dict[str, dict], path, N: float) -> Path:
    """Write fitted parameters with standard errors and fit errors to a text file."""
    lines = ["Parameter estimation results",
             f"Population N = {N:,.0f}",
             ""]
    for name in ("SI", "SIR", "SEIR"):
        est = estimates.get(name, {})
        lines.append(f"[{name}]")
        if "error" in est:
            lines.append(f"  status: failed ({est['error']})")
            lines.append("")
            continue
        for pname, value in est["params"].items():
            se = est["std_errors"].get(pname, float("nan"))
            rel = abs(se / value) * 100.0 if value else float("nan")
            lines.append(f"  {pname} = {value:.6g} +/- {se:.3g} "
                         f"(relative error {rel:.2f}%)")
        lines.append(f"  RMSE = {est['rmse']:.4f}")
        lines.append(f"  MAE = {est['mae']:.4f}")
        lines.append(f"  converged = {est['success']}")
        lines.append("")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
