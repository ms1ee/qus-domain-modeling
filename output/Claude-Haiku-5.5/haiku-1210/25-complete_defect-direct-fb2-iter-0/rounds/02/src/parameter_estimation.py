"""Parameter estimation for SI, SIR and SEIR models fitted to observed data."""

import logging
import os

import numpy as np
from scipy.optimize import least_squares

from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

RESIDUAL_PENALTY = 1e6


def simulate_si(rate, N, I0, days):
    """Simulate SI with infection rate beta*r = rate; returns the model output dict."""
    model = SIModel({"N": N, "beta": rate, "r": 1.0, "S0": N - I0, "I0": I0,
                     "days": days, "dt": 1.0})
    return model.run_simulation()


def simulate_sir(beta, gamma, N, I0, R0, days):
    """Simulate SIR with the given parameters; returns the model output dict."""
    model = SIRModel({"N": N, "beta": beta, "gamma": gamma, "S0": N - I0 - R0,
                      "I0": I0, "R0": R0, "days": days, "dt": 1.0})
    return model.run_simulation()


def simulate_seir(beta, sigma, gamma, N, I0, R0, days):
    """Simulate SEIR with the given parameters (E0 = 0); returns the model output dict."""
    model = SEIRModel({"N": N, "beta": beta, "sigma": sigma, "gamma": gamma,
                       "S0": N - I0 - R0, "E0": 0.0, "I0": I0, "R0": R0,
                       "days": days, "dt": 1.0})
    return model.run_simulation()


def _standard_errors(result):
    """Approximate standard errors from the Jacobian of a least-squares fit."""
    jac = result.jac
    n_obs = result.fun.size
    n_par = result.x.size
    dof = max(n_obs - n_par, 1)
    sse = float(np.sum(result.fun ** 2))
    cov = np.linalg.pinv(jac.T @ jac) * (sse / dof)
    return np.sqrt(np.abs(np.diag(cov)))


def _fit(simulate, x0, lower, upper, I_obs, R_obs=None):
    """Generic least-squares fit.

    simulate(params) must return (predicted_I, predicted_R or None).
    Residuals are scaled by the maximum observed I to improve conditioning.
    """
    I_obs = np.asarray(I_obs, dtype=float)
    scale = max(float(np.max(np.abs(I_obs))), 1.0)
    n_total = I_obs.size * (2 if R_obs is not None else 1)

    def residuals(params):
        try:
            pred_I, pred_R = simulate(params)
        except ValueError:
            return np.full(n_total, RESIDUAL_PENALTY)
        res = (pred_I - I_obs) / scale
        if R_obs is not None:
            res = np.concatenate([res, (pred_R - np.asarray(R_obs, dtype=float)) / scale])
        return res

    result = least_squares(residuals, x0, bounds=(lower, upper), x_scale="jac")
    std_errors = _standard_errors(result)
    pred_I, pred_R = simulate(result.x)
    rmse_I = float(np.sqrt(np.mean((pred_I - I_obs) ** 2)))
    rmse_R = None
    if R_obs is not None:
        rmse_R = float(np.sqrt(np.mean((pred_R - np.asarray(R_obs, dtype=float)) ** 2)))
    return result, std_errors, rmse_I, rmse_R


def _check_series(I_obs, R_obs=None):
    """Validate observed series lengths."""
    if len(I_obs) < 2:
        raise ValueError("at least two observations are required for fitting")
    if R_obs is not None and len(R_obs) != len(I_obs):
        raise ValueError("I and R observations must have the same length")


def fit_si(I_obs, N):
    """Fit the SI infection rate to the observed infected series."""
    _check_series(I_obs)
    I0 = float(I_obs[0])
    days = len(I_obs) - 1

    def simulate(params):
        out = simulate_si(params[0], N, I0, days)
        return out["I"], None

    result, se, rmse_I, _ = _fit(simulate, [0.1], [1e-8], [5.0], I_obs)
    return {"rate": float(result.x[0]), "rate_se": float(se[0]), "rmse_I": rmse_I,
            "success": bool(result.success), "cost": float(result.cost)}


def fit_sir(I_obs, R_obs, N):
    """Fit beta and gamma of the SIR model to observed I and cumulative R."""
    _check_series(I_obs, R_obs)
    I0 = float(I_obs[0])
    R0 = float(R_obs[0])
    days = len(I_obs) - 1

    def simulate(params):
        out = simulate_sir(params[0], params[1], N, I0, R0, days)
        return out["I"], out["R"]

    result, se, rmse_I, rmse_R = _fit(
        simulate, [0.3, 0.1], [1e-8, 1e-8], [5.0, 5.0], I_obs, R_obs
    )
    beta, gamma = float(result.x[0]), float(result.x[1])
    return {
        "beta": beta, "gamma": gamma,
        "beta_se": float(se[0]), "gamma_se": float(se[1]),
        "R0": beta / gamma, "rmse_I": rmse_I, "rmse_R": rmse_R,
        "success": bool(result.success), "cost": float(result.cost),
    }


def fit_seir(I_obs, R_obs, N):
    """Fit beta, sigma and gamma of the SEIR model to observed I and cumulative R.

    The incubation rate sigma is weakly identified from I and R alone; its
    standard error should be interpreted with care.
    """
    _check_series(I_obs, R_obs)
    I0 = float(I_obs[0])
    R0 = float(R_obs[0])
    days = len(I_obs) - 1

    def simulate(params):
        out = simulate_seir(params[0], params[1], params[2], N, I0, R0, days)
        return out["I"], out["R"]

    result, se, rmse_I, rmse_R = _fit(
        simulate, [0.3, 0.2, 0.1], [1e-8, 1e-8, 1e-8], [5.0, 5.0, 5.0], I_obs, R_obs
    )
    beta, sigma, gamma = (float(v) for v in result.x)
    return {
        "beta": beta, "sigma": sigma, "gamma": gamma,
        "beta_se": float(se[0]), "sigma_se": float(se[1]), "gamma_se": float(se[2]),
        "R0": beta / gamma, "rmse_I": rmse_I, "rmse_R": rmse_R,
        "success": bool(result.success), "cost": float(result.cost),
    }


def write_estimation_report(path, N, n_days, si_fit, sir_fit, seir_fit):
    """Write fitted parameter values and errors to a text file."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    lines = [
        "Parameter estimation results",
        "=" * 40,
        f"Population N = {N:.0f}",
        f"Observation window = {n_days} days (days 0..{n_days})",
        "Fitted to daily active infected I and cumulative removed R.",
        "",
        "SI model (infection rate beta*r fitted to I)",
        f"  rate = {si_fit['rate']:.6g} +/- {si_fit['rate_se']:.3g}",
        f"  RMSE(I) = {si_fit['rmse_I']:.4f}",
        f"  converged = {si_fit['success']}",
        "",
        "SIR model",
        f"  beta  = {sir_fit['beta']:.6g} +/- {sir_fit['beta_se']:.3g}",
        f"  gamma = {sir_fit['gamma']:.6g} +/- {sir_fit['gamma_se']:.3g}",
        f"  R0 = beta/gamma = {sir_fit['R0']:.6g}",
        f"  RMSE(I) = {sir_fit['rmse_I']:.4f}, RMSE(R) = {sir_fit['rmse_R']:.4f}",
        f"  converged = {sir_fit['success']}",
        "",
        "SEIR model",
        f"  beta  = {seir_fit['beta']:.6g} +/- {seir_fit['beta_se']:.3g}",
        f"  sigma = {seir_fit['sigma']:.6g} +/- {seir_fit['sigma_se']:.3g} (weakly identified)",
        f"  gamma = {seir_fit['gamma']:.6g} +/- {seir_fit['gamma_se']:.3g}",
        f"  R0 = beta/gamma = {seir_fit['R0']:.6g}",
        f"  RMSE(I) = {seir_fit['rmse_I']:.4f}, RMSE(R) = {seir_fit['rmse_R']:.4f}",
        f"  converged = {seir_fit['success']}",
    ]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("Parameter estimation report written to %s", path)
    return path
