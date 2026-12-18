"""Parameter estimation for the SI, SIR and SEIR models fitted to observed data."""

import logging

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares

import io_utils

logger = logging.getLogger(__name__)

RATE_LOWER = 1e-6
RATE_UPPER = 5.0


def _si_rhs(y, _t, beta, population):
    s, i = y
    new_infections = beta * s * i / population
    return [-new_infections, new_infections]


def _sir_rhs(y, _t, beta, gamma, population):
    s, i, _r = y
    new_infections = beta * s * i / population
    return [-new_infections, new_infections - gamma * i, gamma * i]


def _seir_rhs(y, _t, beta, sigma, gamma, population):
    s, e, i, _r = y
    new_infections = beta * s * i / population
    return [-new_infections, new_infections - sigma * e, sigma * e - gamma * i, gamma * i]


def simulate_si(beta, population, i0, days):
    """Return (S, I) daily trajectories of the SI model."""
    t = np.arange(days + 1, dtype=float)
    sol = odeint(_si_rhs, [population - i0, i0], t, args=(beta, population))
    return sol[:, 0], sol[:, 1]


def simulate_sir(beta, gamma, population, i0, r0, days):
    """Return (S, I, R) daily trajectories of the SIR model."""
    t = np.arange(days + 1, dtype=float)
    s0 = population - i0 - r0
    sol = odeint(_sir_rhs, [s0, i0, r0], t, args=(beta, gamma, population))
    return sol[:, 0], sol[:, 1], sol[:, 2]


def simulate_seir(beta, sigma, gamma, population, e0, i0, r0, days):
    """Return (S, E, I, R) daily trajectories of the SEIR model."""
    t = np.arange(days + 1, dtype=float)
    s0 = population - e0 - i0 - r0
    sol = odeint(_seir_rhs, [s0, e0, i0, r0], t, args=(beta, sigma, gamma, population))
    return sol[:, 0], sol[:, 1], sol[:, 2], sol[:, 3]


def initial_state(series):
    """Initial observed values (E0, I0, R0) used for fitting and prediction."""
    e0 = max(float(series["E"].iloc[0]), 0.0)
    i0 = max(float(series["I"].iloc[0]), 1.0)
    r0 = max(float(series["R"].iloc[0]), 0.0)
    return e0, i0, r0


def _standard_errors(jac, residuals, n_params):
    """Approximate standard errors from the Jacobian at the solution."""
    dof = max(residuals.size - n_params, 1)
    sigma2 = float(np.sum(residuals ** 2)) / dof
    try:
        cov = np.linalg.pinv(jac.T @ jac) * sigma2
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        return np.full(n_params, np.nan)


def _fit(model_name, residual_fn, x0, names):
    """Least-squares fit with bounded positive rates."""
    n = len(names)
    result = least_squares(
        residual_fn, x0, bounds=([RATE_LOWER] * n, [RATE_UPPER] * n)
    )
    se = _standard_errors(result.jac, result.fun, n)
    return {
        "model": model_name,
        "params": {k: float(v) for k, v in zip(names, result.x)},
        "std_errors": {k: float(v) for k, v in zip(names, se)},
        "rmse": float(np.sqrt(np.mean(result.fun ** 2))),
        "mae": float(np.mean(np.abs(result.fun))),
        "cost": float(result.cost),
        "success": bool(result.success),
        "message": str(result.message),
    }


def fit_si(i_obs, population):
    """Fit the SI transmission rate beta to the observed infectious series."""
    i_obs = np.asarray(i_obs, dtype=float)
    days = len(i_obs) - 1
    i0 = max(float(i_obs[0]), 1.0)

    def residual(p):
        _, i_sim = simulate_si(p[0], population, i0, days)
        return i_sim - i_obs

    return _fit("SI", residual, [0.05], ["beta"])


def fit_sir(i_obs, r_obs, population):
    """Fit beta and gamma of the SIR model to observed I and R."""
    i_obs = np.asarray(i_obs, dtype=float)
    r_obs = np.asarray(r_obs, dtype=float)
    days = len(i_obs) - 1
    i0 = max(float(i_obs[0]), 1.0)
    r0 = max(float(r_obs[0]), 0.0)

    def residual(p):
        _, i_sim, r_sim = simulate_sir(p[0], p[1], population, i0, r0, days)
        return np.concatenate([i_sim - i_obs, r_sim - r_obs])

    result = _fit("SIR", residual, [0.1, 0.1], ["beta", "gamma"])
    result["R0_basic"] = result["params"]["beta"] / result["params"]["gamma"]
    return result


def fit_seir(e_obs, i_obs, r_obs, population):
    """Fit beta, sigma and gamma of the SEIR model to observed E, I and R."""
    e_obs = np.asarray(e_obs, dtype=float)
    i_obs = np.asarray(i_obs, dtype=float)
    r_obs = np.asarray(r_obs, dtype=float)
    days = len(i_obs) - 1
    e0 = max(float(e_obs[0]), 0.0)
    i0 = max(float(i_obs[0]), 1.0)
    r0 = max(float(r_obs[0]), 0.0)

    def residual(p):
        _, e_sim, i_sim, r_sim = simulate_seir(p[0], p[1], p[2], population, e0, i0, r0, days)
        return np.concatenate([e_sim - e_obs, i_sim - i_obs, r_sim - r_obs])

    result = _fit("SEIR", residual, [0.5, 0.2, 0.1], ["beta", "sigma", "gamma"])
    result["R0_basic"] = result["params"]["beta"] / result["params"]["gamma"]
    return result


def estimate_models(series, population):
    """Fit SI, SIR and SEIR to the processed series. Failures are reported, not raised."""
    i_obs = series["I"].to_numpy(dtype=float)
    r_obs = series["R"].to_numpy(dtype=float)
    e_obs = series["E"].to_numpy(dtype=float)
    tasks = [
        ("SI", lambda: fit_si(i_obs, population)),
        ("SIR", lambda: fit_sir(i_obs, r_obs, population)),
        ("SEIR", lambda: fit_seir(e_obs, i_obs, r_obs, population)),
    ]
    results = {}
    for name, task in tasks:
        try:
            results[name] = task()
            logger.info("%s fitted: %s", name, results[name]["params"])
        except Exception as exc:  # convergence or numerical failure
            logger.error("Parameter estimation for %s failed: %s", name, exc)
            results[name] = {"model": name, "success": False, "message": str(exc)}
    return results


def write_parameter_estimation(path, results, population):
    """Write fitted parameters, standard errors and fit errors to a text file."""
    lines = [
        "Parameter estimation results (fitted to Hubei COVID-19 data)",
        f"Population N = {population}",
        "Parameters are reported as value +/- standard error.",
        "",
    ]
    for name, res in results.items():
        lines.append(f"[{name}]")
        if "params" not in res:
            lines.append(f"  status: failed ({res.get('message', 'unknown error')})")
            lines.append("")
            continue
        for key, value in res["params"].items():
            se = res["std_errors"][key]
            lines.append(f"  {key} = {value:.6f} +/- {se:.6f}")
        if "R0_basic" in res:
            lines.append(f"  R0 (beta/gamma) = {res['R0_basic']:.4f}")
        lines.append(f"  RMSE = {res['rmse']:.4f}")
        lines.append(f"  MAE = {res['mae']:.4f}")
        lines.append(f"  converged = {res['success']}")
        lines.append("")
    return io_utils.write_lines(path, lines)
