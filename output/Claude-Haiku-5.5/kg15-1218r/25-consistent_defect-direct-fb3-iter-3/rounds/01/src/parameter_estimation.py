"""Parameter estimation for SIR and SEIR models fitted to the processed data.

Least-squares fitting (scipy.optimize.least_squares) of the ODE solution
(scipy.integrate.odeint) to the observed I and R series. Standard errors come
from the Jacobian at the optimum.
"""

import logging

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares

from reporting import write_text

logger = logging.getLogger(__name__)


def _as_float_arrays(*arrays):
    return [np.asarray(a, dtype=float) for a in arrays]


def _standard_errors(result, names):
    """Standard errors from the Jacobian: sqrt(diag(s^2 (J^T J)^-1))."""
    residuals = result.fun
    dof = max(len(residuals) - len(result.x), 1)
    s2 = float(np.sum(residuals ** 2)) / dof
    try:
        cov = np.linalg.pinv(result.jac.T @ result.jac) * s2
        se = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except (np.linalg.LinAlgError, ValueError):
        se = np.full(len(result.x), np.nan)
    return dict(zip(names, [float(v) for v in se]))


def _failed(model, message):
    logger.error("%s parameter estimation failed: %s", model, message)
    return {"model": model, "success": False, "error": message,
            "values": {}, "standard_errors": {}}


def fit_sir(S_obs, I_obs, R_obs):
    """Fit beta and gamma of the SIR model to the observed I and R series."""
    S_obs, I_obs, R_obs = _as_float_arrays(S_obs, I_obs, R_obs)
    N = S_obs[0] + I_obs[0] + R_obs[0]
    I0 = max(I_obs[0], 1.0)  # avoid a dead model when the first day has no active cases
    R0 = R_obs[0]
    y0 = [N - I0 - R0, I0, R0]
    t = np.arange(len(I_obs), dtype=float)
    scale = max(float(np.max(I_obs)), float(np.max(R_obs)), 1.0)

    def rhs(y, _t, beta, gamma):
        S, I, _ = y
        new = beta * S * I / N
        return [-new, new - gamma * I, gamma * I]

    def simulate(params):
        return odeint(rhs, y0, t, args=(params[0], params[1]))

    def residuals(params):
        sol = simulate(params)
        return np.concatenate([(sol[1:, 1] - I_obs[1:]) / scale,
                               (sol[1:, 2] - R_obs[1:]) / scale])

    try:
        result = least_squares(residuals, x0=[0.1, 0.05], bounds=([0.0, 0.0], [5.0, 5.0]),
                               x_scale="jac")
        sol = simulate(result.x)
    except (ValueError, RuntimeError, FloatingPointError) as exc:
        return _failed("SIR", str(exc))

    beta, gamma = float(result.x[0]), float(result.x[1])
    names = ("beta", "gamma")
    return {
        "model": "SIR",
        "success": bool(result.success),
        "N": float(N),
        "values": {"beta": beta, "gamma": gamma,
                   "R0": beta / gamma if gamma > 0 else float("inf")},
        "standard_errors": _standard_errors(result, names),
        "rmse_I": float(np.sqrt(np.mean((sol[:, 1] - I_obs) ** 2))),
        "rmse_R": float(np.sqrt(np.mean((sol[:, 2] - R_obs) ** 2))),
    }


def fit_seir(S_obs, E_obs, I_obs, R_obs):
    """Fit beta, sigma and gamma of the SEIR model (effective beta*r, r = 1).

    The fit uses the observed I and R series; E is only used for the initial
    condition because the exposed series is an approximation.
    """
    S_obs, E_obs, I_obs, R_obs = _as_float_arrays(S_obs, E_obs, I_obs, R_obs)
    N = S_obs[0] + E_obs[0] + I_obs[0] + R_obs[0]
    E0 = max(E_obs[0], 0.0)
    I0 = max(I_obs[0], 1.0)
    R0 = R_obs[0]
    y0 = [N - E0 - I0 - R0, E0, I0, R0]
    t = np.arange(len(I_obs), dtype=float)
    scale = max(float(np.max(I_obs)), float(np.max(R_obs)), 1.0)

    def rhs(y, _t, beta, sigma, gamma):
        S, E, I, _ = y
        new = beta * S * I / N
        return [-new, new - sigma * E, sigma * E - gamma * I, gamma * I]

    def simulate(params):
        return odeint(rhs, y0, t, args=(params[0], params[1], params[2]))

    def residuals(params):
        sol = simulate(params)
        return np.concatenate([(sol[1:, 2] - I_obs[1:]) / scale,
                               (sol[1:, 3] - R_obs[1:]) / scale])

    try:
        result = least_squares(residuals, x0=[0.1, 0.2, 0.05],
                               bounds=([0.0, 0.0, 0.0], [5.0, 5.0, 5.0]), x_scale="jac")
        sol = simulate(result.x)
    except (ValueError, RuntimeError, FloatingPointError) as exc:
        return _failed("SEIR", str(exc))

    beta, sigma, gamma = (float(v) for v in result.x)
    return {
        "model": "SEIR",
        "success": bool(result.success),
        "N": float(N),
        "values": {"beta": beta, "sigma": sigma, "gamma": gamma,
                   "R0": beta / gamma if gamma > 0 else float("inf")},
        "standard_errors": _standard_errors(result, ("beta", "sigma", "gamma")),
        "rmse_I": float(np.sqrt(np.mean((sol[:, 2] - I_obs) ** 2))),
        "rmse_R": float(np.sqrt(np.mean((sol[:, 3] - R_obs) ** 2))),
    }


def write_estimation_report(path, sir_fit, seir_fit, n_days):
    """Write fitted parameter values, standard errors and fit errors to a text file."""
    lines = ["PARAMETER ESTIMATION RESULTS", "=" * 60,
             f"Observation window: {n_days} days (least-squares fit to I and R)", ""]
    for fit in (sir_fit, seir_fit):
        lines.append(f"Model: {fit.get('model', 'unknown')}")
        if not fit.get("success"):
            lines.append(f"  Status: FAILED ({fit.get('error', 'unknown error')})")
            lines.append("")
            continue
        lines.append(f"  Population used: {fit['N']:.1f}")
        lines.append(f"  Optimizer converged: {fit['success']}")
        for name, value in fit["values"].items():
            se = fit["standard_errors"].get(name)
            se_text = "n/a" if se is None or np.isnan(se) else f"{se:.6g}"
            lines.append(f"  {name}: {value:.6g} (standard error {se_text})")
        lines.append(f"  RMSE infectious I: {fit['rmse_I']:.4f}")
        lines.append(f"  RMSE recovered R: {fit['rmse_R']:.4f}")
        lines.append("")
    return write_text(path, lines)
