"""Least-squares parameter estimation for the SI, SIR and SEIR models."""
import logging
from pathlib import Path

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares

logger = logging.getLogger(__name__)


def _si_rhs(y, t, k, N):
    S, I = y
    new_inf = k * S * I / N
    return [-new_inf, new_inf]


def _sir_rhs(y, t, beta, gamma, N):
    S, I, R = y
    new_inf = beta * S * I / N
    return [-new_inf, new_inf - gamma * I, gamma * I]


def _seir_rhs(y, t, beta, sigma, gamma, N):
    S, E, I, R = y
    new_inf = beta * S * I / N
    return [-new_inf, new_inf - sigma * E, sigma * E - gamma * I, gamma * I]


def _least_squares(residual, x0, lower, upper, names):
    """Bounded least squares with standard errors from the Jacobian."""
    result = least_squares(residual, x0, bounds=(lower, upper), method="trf")
    n_obs = result.fun.size
    n_par = len(x0)
    dof = max(n_obs - n_par, 1)
    s2 = 2.0 * result.cost / dof
    try:
        cov = np.linalg.pinv(result.jac.T @ result.jac) * s2
        std_err = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        std_err = np.full(n_par, np.nan)
    return {
        "params": dict(zip(names, result.x.tolist())),
        "std_errors": dict(zip(names, std_err.tolist())),
        "cost": float(result.cost),
        "n_obs": int(n_obs),
        "success": bool(result.success),
        "message": str(result.message),
    }


def _check_series(*series):
    arrays = [np.asarray(s, dtype=float) for s in series]
    n = arrays[0].size
    if n < 3:
        raise ValueError("at least 3 observations are required for fitting")
    if any(a.size != n for a in arrays):
        raise ValueError("observed series must have equal length")
    if not all(np.all(np.isfinite(a)) for a in arrays):
        raise ValueError("observed series contain non-finite values")
    return arrays


def fit_si(I_obs, N, S0=None, I0=None):
    """Fit k = beta*r of the SI model to the infectious series."""
    (I_obs,) = _check_series(I_obs)
    t = np.arange(I_obs.size, dtype=float)
    I0 = float(I_obs[0]) if I0 is None else float(I0)
    S0 = float(N) - I0 if S0 is None else float(S0)

    def residual(p):
        sol = odeint(_si_rhs, [S0, I0], t, args=(p[0], float(N)))
        return (sol[:, 1] - I_obs) / float(N)

    fit = _least_squares(residual, [0.5], [1e-8], [100.0], ["beta_r"])
    sol = odeint(_si_rhs, [S0, I0], t, args=(fit["params"]["beta_r"], float(N)))
    fit["pred_I"] = sol[:, 1]
    fit["pred_R"] = None
    return fit


def fit_sir(I_obs, R_obs, N, S0=None, I0=None, R0=None):
    """Fit beta and gamma of the SIR model to infectious and removed series."""
    I_obs, R_obs = _check_series(I_obs, R_obs)
    t = np.arange(I_obs.size, dtype=float)
    I0 = float(I_obs[0]) if I0 is None else float(I0)
    R0 = float(R_obs[0]) if R0 is None else float(R0)
    S0 = float(N) - I0 - R0 if S0 is None else float(S0)
    y0 = [S0, I0, R0]

    def residual(p):
        sol = odeint(_sir_rhs, y0, t, args=(p[0], p[1], float(N)))
        return np.concatenate([sol[:, 1] - I_obs, sol[:, 2] - R_obs]) / float(N)

    fit = _least_squares(residual, [0.3, 0.1], [1e-6, 1e-6], [5.0, 2.0],
                         ["beta", "gamma"])
    beta, gamma = fit["params"]["beta"], fit["params"]["gamma"]
    fit["R0"] = beta / gamma
    sol = odeint(_sir_rhs, y0, t, args=(beta, gamma, float(N)))
    fit["pred_I"] = sol[:, 1]
    fit["pred_R"] = sol[:, 2]
    return fit


def fit_seir(I_obs, R_obs, N, S0=None, E0=None, I0=None, R0=None):
    """Fit beta, sigma and gamma of the SEIR model to infectious and removed series."""
    I_obs, R_obs = _check_series(I_obs, R_obs)
    t = np.arange(I_obs.size, dtype=float)
    I0 = float(I_obs[0]) if I0 is None else float(I0)
    R0 = float(R_obs[0]) if R0 is None else float(R0)
    E0 = 0.0 if E0 is None else float(E0)
    S0 = float(N) - E0 - I0 - R0 if S0 is None else float(S0)
    y0 = [S0, E0, I0, R0]

    def residual(p):
        sol = odeint(_seir_rhs, y0, t, args=(p[0], p[1], p[2], float(N)))
        return np.concatenate([sol[:, 2] - I_obs, sol[:, 3] - R_obs]) / float(N)

    fit = _least_squares(residual, [0.3, 0.2, 0.1], [1e-6, 1e-6, 1e-6],
                         [10.0, 5.0, 5.0], ["beta", "sigma", "gamma"])
    p = fit["params"]
    fit["R0"] = p["beta"] / p["gamma"]
    sol = odeint(_seir_rhs, y0, t, args=(p["beta"], p["sigma"], p["gamma"], float(N)))
    fit["pred_I"] = sol[:, 2]
    fit["pred_R"] = sol[:, 3]
    return fit


def estimate_all(comp, N):
    """Fit SI, SIR and SEIR models to the compartments DataFrame.

    Failures are recorded as {"error": message} instead of being raised.
    """
    I_obs = comp["I"].to_numpy(dtype=float)
    R_obs = comp["R"].to_numpy(dtype=float)
    E_obs = comp["E"].to_numpy(dtype=float)
    S_obs = comp["S"].to_numpy(dtype=float)
    fits = {}
    try:
        fits["SI"] = fit_si(I_obs, N, S0=S_obs[0], I0=I_obs[0])
    except Exception as exc:
        logger.error("SI fit failed: %s", exc)
        fits["SI"] = {"error": str(exc)}
    try:
        fits["SIR"] = fit_sir(I_obs, R_obs, N, S0=S_obs[0], I0=I_obs[0], R0=R_obs[0])
    except Exception as exc:
        logger.error("SIR fit failed: %s", exc)
        fits["SIR"] = {"error": str(exc)}
    try:
        fits["SEIR"] = fit_seir(I_obs, R_obs, N, S0=S_obs[0], E0=E_obs[0],
                                I0=I_obs[0], R0=R_obs[0])
    except Exception as exc:
        logger.error("SEIR fit failed: %s", exc)
        fits["SEIR"] = {"error": str(exc)}
    return fits


def write_estimation_report(path, fits, I_obs, R_obs):
    """Write fitted values, standard errors, 95% intervals and fit errors."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Parameter estimation results (least squares on Hubei COVID-19 data)", ""]
    for name, fit in fits.items():
        lines.append(f"Model: {name}")
        if "error" in fit:
            lines.append(f"  status: FAILED ({fit['error']})")
            lines.append("")
            continue
        lines.append(f"  status: {'converged' if fit['success'] else 'not converged'} "
                     f"({fit['message']})")
        for pname, value in fit["params"].items():
            se = fit["std_errors"][pname]
            lines.append(f"  {pname} = {value:.6g}  std_error = {se:.3g}  "
                         f"95% CI = [{value - 1.96 * se:.6g}, {value + 1.96 * se:.6g}]")
        if "R0" in fit:
            lines.append(f"  R0 = {fit['R0']:.4f}")
        if fit.get("pred_I") is not None:
            rmse_i = float(np.sqrt(np.mean((fit["pred_I"] - I_obs) ** 2)))
            lines.append(f"  RMSE (infectious) = {rmse_i:.2f}")
        if fit.get("pred_R") is not None:
            rmse_r = float(np.sqrt(np.mean((fit["pred_R"] - R_obs) ** 2)))
            lines.append(f"  RMSE (removed) = {rmse_r:.2f}")
        lines.append(f"  observations = {fit['n_obs']}, final cost = {fit['cost']:.6g}")
        lines.append("")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
