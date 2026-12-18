"""Parameter estimation for SI, SIR and SEIR models fitted to observed data.

Fitting uses non-linear least squares (scipy.optimize.least_squares) on
log-transformed parameters (guaranteeing positivity). Standard errors come from
the Gauss-Newton approximation of the covariance matrix.
"""

import logging
import math

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

from models.seir_model import seir_derivatives
from models.si_model import si_derivatives
from models.sir_model import sir_derivatives

LOGGER = logging.getLogger(__name__)

PENALTY = 1e3
LOG_LOWER = math.log(1e-6)
LOG_UPPER = math.log(10.0)


def _integrate(deriv, y0, t):
    """Integrate an ODE system and return the state at the times ``t``."""
    sol = solve_ivp(
        lambda _t, y: deriv(y),
        (t[0], t[-1]),
        np.asarray(y0, dtype=float),
        t_eval=t,
        rtol=1e-6,
        atol=1e-8,
    )
    if not sol.success or sol.y.shape[1] != len(t):
        raise RuntimeError(f"ODE integration failed: {sol.message}")
    return sol.y


def simulate_si(beta_eff, N, S0, I0, t):
    """SI trajectory; returns array (2, len(t)) with rows S and I."""
    return _integrate(lambda y: si_derivatives(y, beta_eff, N), [S0, I0], t)


def simulate_sir(beta, gamma, N, S0, I0, R0, t):
    """SIR trajectory; returns array (3, len(t)) with rows S, I and R."""
    return _integrate(lambda y: sir_derivatives(y, beta, gamma, N), [S0, I0, R0], t)


def simulate_seir(beta_eff, sigma, gamma, N, S0, E0, I0, R0, t):
    """SEIR trajectory; returns array (4, len(t)) with rows S, E, I and R."""
    return _integrate(
        lambda y: seir_derivatives(y, beta_eff, sigma, gamma, N), [S0, E0, I0, R0], t
    )


def _least_squares_fit(residual_fn, x0, names):
    """Run a bounded log-space least-squares fit and compute standard errors."""
    x0 = np.asarray(x0, dtype=float)
    lower = np.full(len(x0), LOG_LOWER)
    upper = np.full(len(x0), LOG_UPPER)
    result = least_squares(residual_fn, x0, bounds=(lower, upper), method="trf", x_scale="jac")
    p = result.x
    res = result.fun
    jac = result.jac
    m, k = len(res), len(p)
    dof = max(m - k, 1)
    s2 = float(np.sum(res ** 2) / dof)
    try:
        cov = np.linalg.pinv(jac.T @ jac) * s2
        se_log = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        se_log = np.full(k, np.nan)
    values = np.exp(p)
    std_errors = values * se_log  # delta method for exp(log-parameter)
    return {
        "values": {name: float(v) for name, v in zip(names, values)},
        "std_errors": {name: float(s) for name, s in zip(names, std_errors)},
        "success": bool(result.success),
        "message": str(result.message),
        "cost": float(result.cost),
        "n_obs": int(m),
    }


def _metrics(observed, predicted, label):
    """RMSE and MAE of a prediction against observations."""
    err = np.asarray(predicted, float) - np.asarray(observed, float)
    return {f"rmse_{label}": float(np.sqrt(np.mean(err ** 2))), f"mae_{label}": float(np.mean(np.abs(err)))}


def fit_si(series, N):
    """Fit the effective transmission rate beta*r of the SI model to active cases I."""
    S_obs = np.asarray(series["S"], float)
    I_obs = np.asarray(series["I"], float)
    t = np.arange(len(I_obs), dtype=float)
    m = len(t)
    scale = max(float(np.max(I_obs)), 1.0)
    S0, I0 = float(S_obs[0]), float(I_obs[0])

    def residual(p):
        try:
            traj = simulate_si(math.exp(p[0]), N, S0, I0, t)
        except RuntimeError:
            return np.full(m, PENALTY)
        return (traj[1] - I_obs) / scale

    fit = _least_squares_fit(residual, [math.log(0.2)], ["beta_eff"])
    pred = simulate_si(fit["values"]["beta_eff"], N, S0, I0, t)[1]
    fit.update(_metrics(I_obs, pred, "I"))
    fit["model"] = "SI"
    fit["predicted_I"] = pred
    return fit


def fit_sir(series, N):
    """Fit beta and gamma of the SIR model to active cases I and removed R."""
    S_obs = np.asarray(series["S"], float)
    I_obs = np.asarray(series["I"], float)
    R_obs = np.asarray(series["R"], float)
    t = np.arange(len(I_obs), dtype=float)
    m = len(t)
    scale_I = max(float(np.max(I_obs)), 1.0)
    scale_R = max(float(np.max(R_obs)), 1.0)
    S0, I0, R0 = float(S_obs[0]), float(I_obs[0]), float(R_obs[0])

    def residual(p):
        try:
            traj = simulate_sir(math.exp(p[0]), math.exp(p[1]), N, S0, I0, R0, t)
        except RuntimeError:
            return np.full(2 * m, PENALTY)
        return np.concatenate([(traj[1] - I_obs) / scale_I, (traj[2] - R_obs) / scale_R])

    fit = _least_squares_fit(residual, [math.log(0.2), math.log(0.1)], ["beta", "gamma"])
    v = fit["values"]
    traj = simulate_sir(v["beta"], v["gamma"], N, S0, I0, R0, t)
    fit["R0_basic"] = float(v["beta"] / v["gamma"])
    fit.update(_metrics(I_obs, traj[1], "I"))
    fit.update(_metrics(R_obs, traj[2], "R"))
    fit["model"] = "SIR"
    fit["predicted_I"] = traj[1]
    return fit


def fit_seir(series, N):
    """Fit beta*r, sigma and gamma of the SEIR model to active cases I and removed R."""
    S_obs = np.asarray(series["S"], float)
    E_obs = np.asarray(series["E"], float)
    I_obs = np.asarray(series["I"], float)
    R_obs = np.asarray(series["R"], float)
    t = np.arange(len(I_obs), dtype=float)
    m = len(t)
    scale_I = max(float(np.max(I_obs)), 1.0)
    scale_R = max(float(np.max(R_obs)), 1.0)
    S0, E0, I0, R0 = float(S_obs[0]), float(E_obs[0]), float(I_obs[0]), float(R_obs[0])

    def residual(p):
        try:
            traj = simulate_seir(
                math.exp(p[0]), math.exp(p[1]), math.exp(p[2]), N, S0, E0, I0, R0, t
            )
        except RuntimeError:
            return np.full(2 * m, PENALTY)
        return np.concatenate([(traj[2] - I_obs) / scale_I, (traj[3] - R_obs) / scale_R])

    fit = _least_squares_fit(
        residual,
        [math.log(0.3), math.log(0.2), math.log(0.1)],
        ["beta_eff", "sigma", "gamma"],
    )
    v = fit["values"]
    traj = simulate_seir(v["beta_eff"], v["sigma"], v["gamma"], N, S0, E0, I0, R0, t)
    fit["R0_basic"] = float(v["beta_eff"] / v["gamma"])
    fit.update(_metrics(I_obs, traj[2], "I"))
    fit.update(_metrics(R_obs, traj[3], "R"))
    fit["model"] = "SEIR"
    fit["predicted_I"] = traj[2]
    return fit


def estimate_all(series, N):
    """Fit SI, SIR and SEIR models; a failing fit is recorded with an 'error' key."""
    results = {}
    for name, func in (("SI", fit_si), ("SIR", fit_sir), ("SEIR", fit_seir)):
        try:
            results[name] = func(series, N)
            LOGGER.info("Fitted %s: %s", name, results[name]["values"])
        except Exception as exc:  # keep the other models usable
            LOGGER.error("Parameter estimation for %s failed: %s", name, exc)
            results[name] = {"model": name, "error": str(exc)}
    return results
