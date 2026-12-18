"""Parameter estimation for SI, SIR and SEIR models fitted to observed data.

Fitting is done on population fractions (S/N, I/N, ...) so that the rates are
independent of the population size. Residuals are multiplied by RESIDUAL_SCALE
for numerical conditioning, which does not change the minimiser. Available
optimisers: 'trf' and 'dogbox' (scipy.optimize.least_squares) and
'nelder-mead' (scipy.optimize.minimize on the sum of squares).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Tuple

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares, minimize

logger = logging.getLogger(__name__)

RESIDUAL_SCALE = 1e4
SUPPORTED_METHODS = ("trf", "dogbox", "nelder-mead")


@dataclass
class FitResult:
    """Outcome of a parameter fit."""
    model: str
    names: List[str]
    values: np.ndarray
    std_errors: np.ndarray
    rmse: float
    mae: float
    success: bool
    fitted: Dict[str, np.ndarray] = field(default_factory=dict)
    extra: Dict[str, float] = field(default_factory=dict)


# ----------------------------------------------------------------------
# Model right-hand sides (fractions of the population)
# ----------------------------------------------------------------------
def _si_rhs(y, t, k):
    i = y[0]
    return [k * (1.0 - i) * i]


def _sir_rhs(y, t, beta, gamma):
    s, i, _ = y
    new = beta * s * i
    return [-new, new - gamma * i, gamma * i]


def _seir_rhs(y, t, beta, sigma, gamma):
    s, e, i, _ = y
    new = beta * s * i
    return [-new, new - sigma * e, sigma * e - gamma * i, gamma * i]


# ----------------------------------------------------------------------
# Generic machinery
# ----------------------------------------------------------------------
def _as_series(values, name: str) -> np.ndarray:
    arr = np.asarray(values, dtype=float).ravel()
    if arr.size < 3:
        raise ValueError(f"{name} needs at least 3 observations, got {arr.size}")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contains non-finite values")
    return arr


def _check_population(N) -> float:
    if not np.isfinite(N) or N <= 0:
        raise ValueError(f"Population N must be positive, got {N}")
    return float(N)


def _fit(residual_fn: Callable[[np.ndarray], np.ndarray], x0, lower, upper,
         method: str) -> Tuple[np.ndarray, bool]:
    if method not in SUPPORTED_METHODS:
        raise ValueError(f"Unknown fitting method '{method}'; choose from {SUPPORTED_METHODS}")
    if method in ("trf", "dogbox"):
        res = least_squares(residual_fn, x0, bounds=(lower, upper), method=method)
        return np.asarray(res.x, dtype=float), bool(res.success)
    res = minimize(
        lambda p: float(np.sum(residual_fn(p) ** 2)),
        x0,
        method="Nelder-Mead",
        bounds=list(zip(lower, upper)),
        options={"xatol": 1e-9, "fatol": 1e-14, "maxiter": 20000},
    )
    return np.asarray(res.x, dtype=float), bool(res.success)


def _standard_errors(residual_fn, x: np.ndarray, eps: float = 1e-6) -> np.ndarray:
    """Approximate standard errors from the finite-difference Jacobian."""
    base = residual_fn(x)
    n, p = base.size, x.size
    jac = np.empty((n, p))
    for j in range(p):
        h = eps * max(1.0, abs(x[j]))
        xp, xm = x.copy(), x.copy()
        xp[j] += h
        xm[j] -= h
        jac[:, j] = (residual_fn(xp) - residual_fn(xm)) / (2.0 * h)
    dof = max(n - p, 1)
    sigma2 = float(np.sum(base ** 2)) / dof
    try:
        cov = np.linalg.pinv(jac.T @ jac) * sigma2
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        return np.full(p, np.nan)


def _finalize(model, names, x, residual_fn, success, fitted, observed_I, extra) -> FitResult:
    se = _standard_errors(residual_fn, x)
    err = fitted["I"] - observed_I
    result = FitResult(
        model=model,
        names=list(names),
        values=np.asarray(x, dtype=float),
        std_errors=se,
        rmse=float(np.sqrt(np.mean(err ** 2))),
        mae=float(np.mean(np.abs(err))),
        success=success,
        fitted=fitted,
        extra=extra,
    )
    logger.info("%s fit: %s, RMSE(I)=%.3f, converged=%s", model,
                ", ".join(f"{n}={v:.5f}" for n, v in zip(names, x)), result.rmse, success)
    return result


# ----------------------------------------------------------------------
# Public fitting functions
# ----------------------------------------------------------------------
def fit_si(I_obs, N: float, method: str = "trf") -> FitResult:
    """Fit the logistic SI model dI/dt = k * I * (1 - I/N) to active cases."""
    N = _check_population(N)
    I_obs = _as_series(I_obs, "I_obs")
    frac = I_obs / N
    if frac[0] <= 0:
        raise ValueError("SI fitting requires a positive initial infected count")
    t = np.arange(frac.size, dtype=float)

    def simulate(p):
        return odeint(_si_rhs, [frac[0]], t, args=(p[0],))[:, 0]

    def residuals(p):
        return (simulate(p) - frac) * RESIDUAL_SCALE

    x, ok = _fit(residuals, [0.3], [0.0], [10.0], method)
    fitted = {"I": simulate(x) * N}
    return _finalize("SI", ["k"], x, residuals, ok, fitted, I_obs, {"k_beta_times_r": float(x[0])})


def fit_sir(I_obs, R_obs, N: float, method: str = "trf") -> FitResult:
    """Fit beta and gamma of the SIR model to active infectious and removed counts."""
    N = _check_population(N)
    I_obs = _as_series(I_obs, "I_obs")
    R_obs = _as_series(R_obs, "R_obs")
    if I_obs.size != R_obs.size:
        raise ValueError("I_obs and R_obs must have the same length")
    i_frac, r_frac = I_obs / N, R_obs / N
    t = np.arange(I_obs.size, dtype=float)
    init = [1.0 - i_frac[0] - r_frac[0], i_frac[0], r_frac[0]]

    def simulate(p):
        return odeint(_sir_rhs, init, t, args=(p[0], p[1]))

    def residuals(p):
        sol = simulate(p)
        return np.concatenate([(sol[:, 1] - i_frac) * RESIDUAL_SCALE,
                               (sol[:, 2] - r_frac) * RESIDUAL_SCALE])

    x, ok = _fit(residuals, [0.3, 0.1], [0.0, 0.0], [5.0, 5.0], method)
    sol = simulate(x)
    fitted = {"I": sol[:, 1] * N, "R": sol[:, 2] * N}
    r0 = float(x[0] / x[1]) if x[1] > 0 else float("inf")
    return _finalize("SIR", ["beta", "gamma"], x, residuals, ok, fitted, I_obs,
                     {"R0": r0})


def fit_seir(E_obs, I_obs, R_obs, N: float, method: str = "trf") -> FitResult:
    """Fit beta, sigma and gamma of the SEIR model to exposed, infectious and removed counts."""
    N = _check_population(N)
    E_obs = _as_series(E_obs, "E_obs")
    I_obs = _as_series(I_obs, "I_obs")
    R_obs = _as_series(R_obs, "R_obs")
    if not (E_obs.size == I_obs.size == R_obs.size):
        raise ValueError("E_obs, I_obs and R_obs must have the same length")
    e_frac, i_frac, r_frac = E_obs / N, I_obs / N, R_obs / N
    t = np.arange(I_obs.size, dtype=float)
    init = [1.0 - e_frac[0] - i_frac[0] - r_frac[0], e_frac[0], i_frac[0], r_frac[0]]

    def simulate(p):
        return odeint(_seir_rhs, init, t, args=(p[0], p[1], p[2]))

    def residuals(p):
        sol = simulate(p)
        return np.concatenate([(sol[:, 1] - e_frac) * RESIDUAL_SCALE,
                               (sol[:, 2] - i_frac) * RESIDUAL_SCALE,
                               (sol[:, 3] - r_frac) * RESIDUAL_SCALE])

    x, ok = _fit(residuals, [0.3, 0.2, 0.1], [0.0, 0.0, 0.0], [5.0, 5.0, 5.0], method)
    sol = simulate(x)
    fitted = {"E": sol[:, 1] * N, "I": sol[:, 2] * N, "R": sol[:, 3] * N}
    r0 = float(x[0] / x[2]) if x[2] > 0 else float("inf")
    return _finalize("SEIR", ["beta", "sigma", "gamma"], x, residuals, ok, fitted,
                     I_obs, {"R0": r0})


def write_estimation_report(path, results: List[FitResult], N: float) -> Path:
    """Write fitted values, standard errors and fit metrics to a text file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Parameter estimation results",
        f"Population N = {N:.0f}",
        "Values are estimates +/- approximate standard error (Jacobian based).",
        "",
    ]
    for res in results:
        lines.append(f"Model: {res.model}")
        for name, value, err in zip(res.names, res.values, res.std_errors):
            lines.append(f"  {name} = {value:.6f} +/- {err:.6f}")
        for key, value in res.extra.items():
            lines.append(f"  {key} = {value:.4f}")
        lines.append(f"  RMSE(I) = {res.rmse:.4f}")
        lines.append(f"  MAE(I)  = {res.mae:.4f}")
        lines.append(f"  converged = {res.success}")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
