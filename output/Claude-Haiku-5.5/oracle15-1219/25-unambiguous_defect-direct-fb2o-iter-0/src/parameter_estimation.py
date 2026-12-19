"""Parameter estimation for SI, SIR and SEIR models fitted to observed data."""

import logging
import math
import os

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares, minimize

logger = logging.getLogger(__name__)


def _si_rhs(y, t, beta, N):
    S, I = y
    flow = beta * S * I / N
    return [-flow, flow]


def _sir_rhs(y, t, beta, gamma, N):
    S, I, _ = y
    infection = beta * S * I / N
    return [-infection, infection - gamma * I, gamma * I]


def _seir_rhs(y, t, beta, sigma, gamma, N):
    S, E, I, _ = y
    infection = beta * S * I / N
    return [-infection, infection - sigma * E, sigma * E - gamma * I, gamma * I]


def predict_si(beta_times_r, N, I0, t):
    """Predicted infectious counts (column vector) for the SI model."""
    S0 = max(N - I0, 0.0)
    sol = odeint(_si_rhs, [S0, I0], t, args=(beta_times_r, N))
    return sol[:, 1:2]


def predict_sir(beta, gamma, N, I0, R0, t):
    """Predicted (I, R) columns for the SIR model."""
    S0 = max(N - I0 - R0, 0.0)
    sol = odeint(_sir_rhs, [S0, I0, R0], t, args=(beta, gamma, N))
    return sol[:, 1:3]


def predict_seir(beta_times_r, sigma, gamma, N, E0, I0, R0, t):
    """Predicted (I, R) columns for the SEIR model."""
    S0 = max(N - E0 - I0 - R0, 0.0)
    sol = odeint(_seir_rhs, [S0, E0, I0, R0], t, args=(beta_times_r, sigma, gamma, N))
    return sol[:, 2:4]


def _numerical_jacobian(residual_fn, p):
    """Forward-difference Jacobian of the residual vector at ``p``."""
    r0 = residual_fn(p)
    jac = np.zeros((r0.size, p.size))
    for i in range(p.size):
        h = 1e-6 * max(1.0, abs(p[i]))
        pp = p.copy()
        pp[i] += h
        jac[:, i] = (residual_fn(pp) - r0) / h
    return jac


def _fit(simulate, observed, x0, lower, upper, names):
    """Fit model parameters by least squares and Nelder-Mead; keep the better result.

    ``simulate(p)`` must return an array with the same shape as ``observed``.
    Residuals are scaled per column so that all observed series have
    comparable weight.
    """
    observed = np.asarray(observed, dtype=float)
    lower = np.asarray(lower, dtype=float)
    upper = np.asarray(upper, dtype=float)
    x0 = np.clip(np.asarray(x0, dtype=float), lower, upper)
    scale = np.maximum(np.max(np.abs(observed), axis=0), 1.0)
    penalty = np.full(observed.size, 1e3)

    def residuals(p):
        p = np.clip(p, lower, upper)
        try:
            pred = simulate(p)
        except Exception:  # noqa: BLE001 - failed integrations are penalised
            return penalty
        if pred.shape != observed.shape or not np.all(np.isfinite(pred)):
            return penalty
        return ((pred - observed) / scale).ravel()

    ls = least_squares(residuals, x0, bounds=(lower, upper), method="trf", max_nfev=500)
    best_x = np.clip(ls.x, lower, upper)
    best_cost = float(np.sum(ls.fun ** 2))
    method = "least_squares (trf)"

    nm = minimize(
        lambda p: float(np.sum(residuals(p) ** 2)),
        x0,
        method="Nelder-Mead",
        options={"maxiter": 2000, "xatol": 1e-8, "fatol": 1e-12},
    )
    if nm.fun < best_cost:
        best_x = np.clip(nm.x, lower, upper)
        best_cost = float(nm.fun)
        method = "Nelder-Mead"

    res = residuals(best_x)
    jac = _numerical_jacobian(residuals, best_x)
    dof = max(res.size - best_x.size, 1)
    s2 = float(np.sum(res ** 2)) / dof
    try:
        cov = np.linalg.pinv(jac.T @ jac) * s2
        std_errors = np.sqrt(np.abs(np.diag(cov)))
    except np.linalg.LinAlgError:
        std_errors = np.full(best_x.size, math.nan)

    pred = simulate(best_x)
    residual_raw = observed - pred
    ss_res = float(np.sum(residual_raw ** 2))
    ss_tot = float(np.sum((observed - observed.mean(axis=0)) ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else math.nan
    rmse = math.sqrt(ss_res / observed.size)

    return {
        "values": {name: float(v) for name, v in zip(names, best_x)},
        "std_errors": {name: float(se) for name, se in zip(names, std_errors)},
        "rmse": rmse,
        "r2": r2,
        "method": method,
        "cost": best_cost,
        "n_observations": int(observed.size),
    }


def fit_si(I_obs, N):
    """Estimate beta*r for the SI model from observed active infections."""
    I_obs = np.asarray(I_obs, dtype=float).reshape(-1, 1)
    t = np.arange(len(I_obs), dtype=float)
    I0 = max(float(I_obs[0, 0]), 1.0)
    simulate = lambda p: predict_si(p[0], N, I0, t)  # noqa: E731
    return _fit(simulate, I_obs, x0=[0.2], lower=[0.0], upper=[20.0], names=["beta_times_r"])


def fit_sir(I_obs, R_obs, N):
    """Estimate beta and gamma for the SIR model from observed I and R."""
    I_obs = np.asarray(I_obs, dtype=float)
    R_obs = np.asarray(R_obs, dtype=float)
    observed = np.column_stack([I_obs, R_obs])
    t = np.arange(len(I_obs), dtype=float)
    I0 = max(float(I_obs[0]), 1.0)
    R0 = max(float(R_obs[0]), 0.0)
    simulate = lambda p: predict_sir(p[0], p[1], N, I0, R0, t)  # noqa: E731
    return _fit(
        simulate,
        observed,
        x0=[0.3, 0.1],
        lower=[0.0, 1e-4],
        upper=[5.0, 2.0],
        names=["beta", "gamma"],
    )


def fit_seir(I_obs, R_obs, N, E_obs=None):
    """Estimate beta*r, sigma and gamma for the SEIR model from observed I and R.

    The exposed population is not observed directly, so only I and R enter the
    fit; ``E_obs`` (if given) only supplies the initial exposed count.
    """
    I_obs = np.asarray(I_obs, dtype=float)
    R_obs = np.asarray(R_obs, dtype=float)
    observed = np.column_stack([I_obs, R_obs])
    t = np.arange(len(I_obs), dtype=float)
    I0 = max(float(I_obs[0]), 1.0)
    R0 = max(float(R_obs[0]), 0.0)
    E0 = max(float(E_obs[0]), 0.0) if E_obs is not None else 0.0
    simulate = lambda p: predict_seir(p[0], p[1], p[2], N, E0, I0, R0, t)  # noqa: E731
    return _fit(
        simulate,
        observed,
        x0=[0.5, 0.2, 0.1],
        lower=[0.0, 1e-3, 1e-3],
        upper=[20.0, 2.0, 2.0],
        names=["beta_times_r", "sigma", "gamma"],
    )


def write_parameter_estimation(results, path):
    """Write fitted values, standard errors and fit statistics to a text file."""
    lines = ["Parameter estimation results", "=" * 40, ""]
    for model_name, fit in results.items():
        lines.append(f"Model: {model_name}")
        if not fit:
            lines.append("  fit unavailable (see log for details)")
            lines.append("")
            continue
        lines.append(f"  method: {fit['method']}")
        for name, value in fit["values"].items():
            se = fit["std_errors"].get(name, math.nan)
            rel = abs(se / value) * 100.0 if value != 0 and math.isfinite(se) else math.nan
            lines.append(
                f"  {name} = {value:.6g} +/- {se:.3g} (relative error {rel:.2f}%)"
            )
        lines.append(f"  RMSE = {fit['rmse']:.4f}")
        lines.append(f"  R^2 = {fit['r2']:.4f}")
        lines.append(f"  observations = {fit['n_observations']}")
        lines.append("")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    logger.info("Parameter estimation results written to %s", path)
    return path
