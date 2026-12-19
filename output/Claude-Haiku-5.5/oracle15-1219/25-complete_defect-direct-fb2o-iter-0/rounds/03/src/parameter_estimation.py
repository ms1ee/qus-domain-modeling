"""Least-squares parameter estimation for SI, SIR and SEIR models."""

import logging
from pathlib import Path

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares

LOGGER = logging.getLogger(__name__)
LOWER_BOUND = 1e-6


# ----------------------------------------------------------------- ODE systems
def _si_derivatives(y, t, beta, N):
    S, I = y
    new = beta * S * I / N
    return [-new, new]


def _sir_derivatives(y, t, beta, gamma, N):
    S, I, R = y
    new = beta * S * I / N
    return [-new, new - gamma * I, gamma * I]


def _seir_derivatives(y, t, beta, sigma, gamma, N, eps):
    S, E, I, R = y
    new = beta * S * (I + eps * E) / N
    return [-new, new - sigma * E, sigma * E - gamma * I, gamma * I]


def simulate_si(beta, N, S0, I0, n_points):
    """Simulate SI on n_points daily samples; returns dict with S and I."""
    t = np.arange(n_points, dtype=float)
    sol = odeint(_si_derivatives, [S0, I0], t, args=(beta, N))
    return {"S": sol[:, 0], "I": sol[:, 1]}


def simulate_sir(beta, gamma, N, I0, R0, n_points):
    """Simulate SIR on n_points daily samples; returns dict with S, I and R."""
    S0 = N - I0 - R0
    t = np.arange(n_points, dtype=float)
    sol = odeint(_sir_derivatives, [S0, I0, R0], t, args=(beta, gamma, N))
    return {"S": sol[:, 0], "I": sol[:, 1], "R": sol[:, 2]}


def simulate_seir(beta, sigma, gamma, N, E0, I0, R0, n_points, eps=0.0):
    """Simulate SEIR; eps is the relative infectiousness of exposed individuals."""
    S0 = N - E0 - I0 - R0
    t = np.arange(n_points, dtype=float)
    sol = odeint(_seir_derivatives, [S0, E0, I0, R0], t,
                 args=(beta, sigma, gamma, N, eps))
    return {"S": sol[:, 0], "E": sol[:, 1], "I": sol[:, 2], "R": sol[:, 3]}


# ------------------------------------------------------------------- utilities
def _validate_observations(values):
    arr = np.asarray(values, dtype=float)
    if arr.ndim != 1 or arr.size < 3:
        raise ValueError("observations must be a 1-D array with at least 3 points")
    if not np.all(np.isfinite(arr)):
        raise ValueError("observations contain non-finite values")
    return arr


def _scaled_residuals(predictions, observations):
    """Residuals divided by the magnitude of each observed series."""
    parts = []
    for pred, obs in zip(predictions, observations):
        scale = max(float(np.max(np.abs(obs))), 1.0)
        parts.append((np.asarray(pred, dtype=float) - obs) / scale)
    return np.concatenate(parts)


def _rmse(pred, obs):
    diff = np.asarray(pred, dtype=float) - np.asarray(obs, dtype=float)
    return float(np.sqrt(np.mean(diff ** 2)))


def _least_squares_fit(residual_fn, starts, lower, upper, names, n_obs):
    """Multi-start bounded least squares with covariance-based standard errors."""
    best = None
    for start in starts:
        try:
            result = least_squares(residual_fn, np.asarray(start, dtype=float),
                                   bounds=(lower, upper), max_nfev=300)
        except (ValueError, RuntimeError, FloatingPointError) as exc:
            LOGGER.warning("Optimisation from start %s failed: %s", start, exc)
            continue
        if not np.all(np.isfinite(result.fun)):
            continue
        if best is None or result.cost < best.cost:
            best = result
    if best is None:
        raise RuntimeError("Parameter estimation failed for all starting points")

    dof = max(n_obs - len(names), 1)
    scale = 2.0 * best.cost / dof
    try:
        cov = np.linalg.pinv(best.jac.T @ best.jac) * scale
        errors = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        errors = np.full(len(names), np.nan)

    return {
        "params": {name: float(v) for name, v in zip(names, best.x)},
        "std_errors": {name: float(e) for name, e in zip(names, errors)},
        "success": bool(best.success),
        "scaled_cost": float(best.cost),
    }


# ------------------------------------------------------------------ estimators
def fit_si(I_obs, N):
    """Estimate the SI transmission parameter beta from active infections."""
    I_obs = _validate_observations(I_obs)
    n = len(I_obs)
    I0 = max(float(I_obs[0]), 1.0)
    S0 = float(N) - I0

    def residuals(p):
        sim = simulate_si(p[0], N, S0, I0, n)
        return _scaled_residuals([sim["I"]], [I_obs])

    fit = _least_squares_fit(residuals, [[b] for b in (0.05, 0.2, 0.5)],
                             np.array([LOWER_BOUND]), np.array([5.0]), ["beta"], n)
    sim = simulate_si(fit["params"]["beta"], N, S0, I0, n)
    fit["initial"] = {"S0": S0, "I0": I0}
    fit["rmse_I"] = _rmse(sim["I"], I_obs)
    fit["N"] = float(N)
    return fit


def fit_sir(I_obs, R_obs, N):
    """Estimate beta and gamma of the SIR model from I and R observations."""
    I_obs = _validate_observations(I_obs)
    R_obs = _validate_observations(R_obs)
    if I_obs.size != R_obs.size:
        raise ValueError("I and R observations must have equal length")
    n = len(I_obs)
    I0 = max(float(I_obs[0]), 1.0)
    R0 = max(float(R_obs[0]), 0.0)

    def residuals(p):
        sim = simulate_sir(p[0], p[1], N, I0, R0, n)
        return _scaled_residuals([sim["I"], sim["R"]], [I_obs, R_obs])

    starts = [[b, g] for b in (0.1, 0.3, 0.6) for g in (0.05, 0.2)]
    fit = _least_squares_fit(residuals, starts,
                             np.array([LOWER_BOUND, LOWER_BOUND]),
                             np.array([5.0, 2.0]), ["beta", "gamma"], 2 * n)
    p = fit["params"]
    sim = simulate_sir(p["beta"], p["gamma"], N, I0, R0, n)
    fit["initial"] = {"I0": I0, "R0": R0}
    fit["R0"] = p["beta"] / p["gamma"] if p["gamma"] > 0 else float("nan")
    fit["rmse_I"] = _rmse(sim["I"], I_obs)
    fit["rmse_R"] = _rmse(sim["R"], R_obs)
    fit["N"] = float(N)
    return fit


def fit_seir(I_obs, R_obs, N, E0):
    """Estimate beta, sigma and gamma of SEIR; E0 is taken from preprocessed data."""
    I_obs = _validate_observations(I_obs)
    R_obs = _validate_observations(R_obs)
    if I_obs.size != R_obs.size:
        raise ValueError("I and R observations must have equal length")
    n = len(I_obs)
    E0 = max(float(E0), 0.0)
    I0 = max(float(I_obs[0]), 1.0)
    R0 = max(float(R_obs[0]), 0.0)

    def residuals(p):
        sim = simulate_seir(p[0], p[1], p[2], N, E0, I0, R0, n)
        return _scaled_residuals([sim["I"], sim["R"]], [I_obs, R_obs])

    starts = [[b, s, g] for b in (0.1, 0.3) for s in (0.1, 0.5) for g in (0.05, 0.2)]
    fit = _least_squares_fit(residuals, starts,
                             np.array([LOWER_BOUND] * 3),
                             np.array([5.0, 2.0, 2.0]),
                             ["beta", "sigma", "gamma"], 2 * n)
    p = fit["params"]
    sim = simulate_seir(p["beta"], p["sigma"], p["gamma"], N, E0, I0, R0, n)
    fit["initial"] = {"E0": E0, "I0": I0, "R0": R0}
    fit["R0"] = p["beta"] / p["gamma"] if p["gamma"] > 0 else float("nan")
    fit["rmse_I"] = _rmse(sim["I"], I_obs)
    fit["rmse_R"] = _rmse(sim["R"], R_obs)
    fit["N"] = float(N)
    return fit


# --------------------------------------------------------------------- report
def _format_fit(name, fit):
    lines = [f"{name} model"]
    for key, value in fit["params"].items():
        se = fit["std_errors"].get(key, float("nan"))
        lines.append(f"  {key} = {value:.6f} +/- {se:.6f}")
    if "R0" in fit:
        lines.append(f"  R0 = beta/gamma = {fit['R0']:.4f}")
    lines.append(f"  RMSE (active infections I) = {fit.get('rmse_I', float('nan')):.4f}")
    if "rmse_R" in fit:
        lines.append(f"  RMSE (removed R) = {fit['rmse_R']:.4f}")
    lines.append(f"  optimiser converged = {fit['success']}")
    return lines


def write_estimation_report(path, sir_fit, seir_fit, population, n_points):
    """Write fitted parameter values and their standard errors to a text file."""
    lines = [
        "Parameter estimation results (Hubei Province COVID-19 data)",
        f"Population N = {population}",
        f"Observation points = {n_points}",
        "Errors are asymptotic standard errors from the least-squares Jacobian.",
        "",
    ]
    lines += _format_fit("SIR", sir_fit) + [""]
    lines += _format_fit("SEIR", seir_fit)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
