"""Least-squares parameter estimation for the SI, SIR and SEIR models.

For the SI and SEIR fits the contact rate is fixed to r = 1, so the fitted
``beta`` is the effective transmission coefficient (beta * r).
"""

import numpy as np
from scipy.optimize import least_squares

from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel

FIT_DT = 0.5
PENALTY = 1e3


def _as_series(values, name, min_len=4):
    """Validate an observed series."""
    arr = np.asarray(values, dtype=float).ravel()
    if arr.size < min_len:
        raise ValueError(f"{name}: need at least {min_len} observations, got {arr.size}")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name}: contains non-finite values")
    return arr


def initial_infected_count(I_obs):
    """Initial infectious count used for simulations (at least one individual)."""
    return max(float(I_obs[0]), 1.0)


def initial_recovered_count(R_obs):
    """Initial recovered count used for simulations."""
    return max(float(R_obs[0]), 0.0)


def simulate_si(params, N, I0, days):
    """Simulate the SI model and return the infectious trajectory."""
    model = SIModel({"N": N, "beta": params["beta"], "r": 1.0, "I0": I0,
                     "S0": N - I0, "days": days, "dt": FIT_DT})
    return model.run_simulation()["I"]


def simulate_sir(params, N, I0, R0, days):
    """Simulate the SIR model and return (I, R) trajectories."""
    model = SIRModel({"N": N, "beta": params["beta"], "gamma": params["gamma"],
                      "I0": I0, "R0": R0, "S0": N - I0 - R0,
                      "days": days, "dt": FIT_DT})
    result = model.run_simulation()
    return result["I"], result["R"]


def simulate_seir(params, N, E0, I0, R0, days):
    """Simulate the SEIR model and return (E, I, R) trajectories."""
    model = SEIRModel({"N": N, "beta": params["beta"], "sigma": params["sigma"],
                       "gamma": params["gamma"], "r": 1.0, "E0": E0, "I0": I0,
                       "R0": R0, "S0": N - E0 - I0 - R0,
                       "days": days, "dt": FIT_DT})
    result = model.run_simulation()
    return result["E"], result["I"], result["R"]


def _std_errors(jac, residuals, n_params):
    """Approximate standard errors from the Jacobian at the optimum."""
    dof = max(len(residuals) - n_params, 1)
    s2 = float(np.sum(residuals ** 2) / dof)
    cov = s2 * np.linalg.pinv(jac.T @ jac)
    return np.sqrt(np.clip(np.diag(cov), 0.0, None))


def _rmse(a, b):
    return float(np.sqrt(np.mean((np.asarray(a) - np.asarray(b)) ** 2)))


def fit_si(I_obs, N):
    """Fit the effective transmission coefficient of the SI model to I(t)."""
    I_obs = _as_series(I_obs, "I")
    I0 = initial_infected_count(I_obs)
    days = I_obs.size - 1
    scale = max(float(np.max(I_obs)), 1.0)

    def residual(p):
        try:
            pred = simulate_si({"beta": p[0]}, N, I0, days)
        except (RuntimeError, ValueError):
            return np.full(I_obs.size, PENALTY)
        return (pred - I_obs) / scale

    result = least_squares(residual, x0=[0.5], bounds=([1e-6], [10.0]))
    beta = float(result.x[0])
    se = _std_errors(result.jac, result.fun, 1)
    pred = simulate_si({"beta": beta}, N, I0, days)
    return {
        "beta": beta,
        "beta_se": float(se[0]),
        "rmse_I": _rmse(pred, I_obs),
        "success": bool(result.success),
    }


def fit_sir(I_obs, R_obs, N):
    """Fit beta and gamma of the SIR model to I(t) and R(t)."""
    I_obs = _as_series(I_obs, "I")
    R_obs = _as_series(R_obs, "R")
    if I_obs.size != R_obs.size:
        raise ValueError("I and R series must have the same length")
    I0 = initial_infected_count(I_obs)
    R0 = initial_recovered_count(R_obs)
    days = I_obs.size - 1
    scale = max(float(np.max(I_obs)), float(np.max(R_obs)), 1.0)

    def residual(p):
        try:
            pred_i, pred_r = simulate_sir({"beta": p[0], "gamma": p[1]}, N, I0, R0, days)
        except (RuntimeError, ValueError):
            return np.full(2 * I_obs.size, PENALTY)
        return np.concatenate([(pred_i - I_obs), (pred_r - R_obs)]) / scale

    result = least_squares(residual, x0=[0.3, 0.1],
                           bounds=([1e-6, 1e-6], [10.0, 10.0]))
    beta, gamma = (float(v) for v in result.x)
    se = _std_errors(result.jac, result.fun, 2)
    pred_i, pred_r = simulate_sir({"beta": beta, "gamma": gamma}, N, I0, R0, days)
    return {
        "beta": beta,
        "beta_se": float(se[0]),
        "gamma": gamma,
        "gamma_se": float(se[1]),
        "R0_basic": beta / gamma,
        "rmse_I": _rmse(pred_i, I_obs),
        "rmse_R": _rmse(pred_r, R_obs),
        "success": bool(result.success),
    }


def fit_seir(I_obs, R_obs, N, E_obs=None):
    """Fit beta (effective), sigma and gamma of the SEIR model to I(t) and R(t)."""
    I_obs = _as_series(I_obs, "I")
    R_obs = _as_series(R_obs, "R")
    if I_obs.size != R_obs.size:
        raise ValueError("I and R series must have the same length")
    E_series = np.zeros_like(I_obs) if E_obs is None else _as_series(E_obs, "E")
    E0 = max(float(E_series[0]), 0.0)
    I0 = initial_infected_count(I_obs)
    R0 = initial_recovered_count(R_obs)
    days = I_obs.size - 1
    scale = max(float(np.max(I_obs)), float(np.max(R_obs)), 1.0)

    def residual(p):
        params = {"beta": p[0], "sigma": p[1], "gamma": p[2]}
        try:
            _, pred_i, pred_r = simulate_seir(params, N, E0, I0, R0, days)
        except (RuntimeError, ValueError):
            return np.full(2 * I_obs.size, PENALTY)
        return np.concatenate([(pred_i - I_obs), (pred_r - R_obs)]) / scale

    result = least_squares(residual, x0=[0.4, 0.2, 0.1],
                           bounds=([1e-6, 1e-3, 1e-6], [10.0, 2.0, 2.0]))
    beta, sigma, gamma = (float(v) for v in result.x)
    se = _std_errors(result.jac, result.fun, 3)
    _, pred_i, pred_r = simulate_seir({"beta": beta, "sigma": sigma, "gamma": gamma},
                                      N, E0, I0, R0, days)
    return {
        "beta": beta,
        "beta_se": float(se[0]),
        "sigma": sigma,
        "sigma_se": float(se[1]),
        "gamma": gamma,
        "gamma_se": float(se[2]),
        "R0_basic": beta / gamma,
        "rmse_I": _rmse(pred_i, I_obs),
        "rmse_R": _rmse(pred_r, R_obs),
        "success": bool(result.success),
    }


def estimate_parameters(I_obs, R_obs, E_obs, population):
    """Fit SI, SIR and SEIR models; failures are reported per model, not raised."""
    results = {}
    attempts = {
        "SI": lambda: fit_si(I_obs, population),
        "SIR": lambda: fit_sir(I_obs, R_obs, population),
        "SEIR": lambda: fit_seir(I_obs, R_obs, population, E_obs),
    }
    for name, attempt in attempts.items():
        try:
            results[name] = attempt()
        except (RuntimeError, ValueError, np.linalg.LinAlgError) as exc:
            results[name] = {"error": str(exc)}
    return results


def _format_value(value):
    if isinstance(value, (float, np.floating)):
        return f"{float(value):.6g}"
    return str(value)


def write_parameter_estimation(results, path):
    """Write fitted parameters, standard errors and fit errors to a text file."""
    lines = [
        "Parameter estimation results",
        "=" * 40,
        "Data: Hubei Province COVID-19 daily compartments (see data/*.txt)",
        "Note: SI and SEIR 'beta' denotes the effective coefficient beta*r (r=1 in fit).",
        "",
    ]
    for name in ("SI", "SIR", "SEIR"):
        res = results.get(name, {})
        lines.append(f"[{name}]")
        if "error" in res:
            lines.append(f"  status: failed ({res['error']})")
        else:
            for key, value in res.items():
                if key.endswith("_se"):
                    continue
                if key + "_se" in res:
                    lines.append(f"  {key} = {_format_value(value)} "
                                 f"+/- {_format_value(res[key + '_se'])}")
                else:
                    lines.append(f"  {key} = {_format_value(value)}")
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return path
