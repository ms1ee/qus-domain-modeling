"""Parameter estimation for SI, SIR and SEIR models fitted to observed epidemic data.

Fitting uses bounded nonlinear least squares (scipy.optimize.least_squares) with
several starting points.  Standard errors come from the Jacobian at the optimum.
"""

import logging
from pathlib import Path

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

logger = logging.getLogger(__name__)


def _si_rhs(t, y, params, N):
    S, I = y
    new = params[0] * S * I / N
    return [-new, new]


def _sir_rhs(t, y, params, N):
    S, I, R = y
    beta, gamma = params
    new = beta * S * I / N
    return [-new, new - gamma * I, gamma * I]


def _seir_rhs(t, y, params, N):
    S, E, I, R = y
    beta, sigma, gamma = params
    new = beta * S * I / N
    return [-new, new - sigma * E, sigma * E - gamma * I, gamma * I]


def _simulate(rhs, y0, t, params, N):
    """Integrate the ODE at the observation times; returns None on failure."""
    try:
        sol = solve_ivp(rhs, (float(t[0]), float(t[-1])), y0, t_eval=t, args=(params, N),
                        method="LSODA", rtol=1e-6, atol=1e-6)
    except (ValueError, FloatingPointError, ZeroDivisionError):
        return None
    if not sol.success or sol.y.shape[1] != len(t):
        return None
    return sol.y


def _check_series(t, *series):
    """Validate that observation arrays are consistent."""
    if len(t) < 3:
        raise ValueError("at least three observations are required for parameter estimation")
    for arr in series:
        if len(arr) != len(t):
            raise ValueError("observed series must have the same length as the time vector")
        if not np.all(np.isfinite(arr)):
            raise ValueError("observed series contains non-finite values")


def _fit_model(name, rhs, y0, guesses, bounds, param_names, t, observed_names, observed,
               observe, N):
    """Generic multi-start least-squares fit with standard-error estimation."""
    scales = [max(float(np.max(np.abs(obs))), 1.0) for obs in observed]
    n_resid = int(sum(len(obs) for obs in observed))

    def residuals(params):
        Y = _simulate(rhs, y0, t, params, N)
        if Y is None:
            return np.full(n_resid, 1e3)
        preds = observe(Y)
        return np.concatenate([(p - o) / s for p, o, s in zip(preds, observed, scales)])

    best = None
    for guess in guesses:
        try:
            result = least_squares(residuals, np.asarray(guess, dtype=float), bounds=bounds,
                                   method="trf", x_scale="jac")
        except ValueError as exc:
            logger.warning("%s fit from guess %s failed: %s", name, guess, exc)
            continue
        if best is None or result.cost < best.cost:
            best = result
    if best is None:
        raise RuntimeError(f"{name} parameter estimation failed for all starting points")

    params = best.x
    Y = _simulate(rhs, y0, t, params, N)
    if Y is None:
        preds = [np.full(len(o), np.nan) for o in observed]
    else:
        preds = observe(Y)

    dof = max(n_resid - len(params), 1)
    s2 = float(np.sum(best.fun ** 2) / dof)
    try:
        cov = np.linalg.pinv(best.jac.T @ best.jac) * s2
        std_errors = np.sqrt(np.abs(np.diag(cov)))
    except np.linalg.LinAlgError:
        std_errors = np.full(len(params), np.nan)

    errors = np.concatenate([p - o for p, o in zip(preds, observed)])
    rmse = float(np.sqrt(np.nanmean(errors ** 2)))
    mae = float(np.nanmean(np.abs(errors)))
    logger.info("%s fit: params=%s rmse=%.3f", name, np.round(params, 6), rmse)
    return {
        "model": name,
        "parameters": {k: float(v) for k, v in zip(param_names, params)},
        "std_errors": {k: float(v) for k, v in zip(param_names, std_errors)},
        "rmse": rmse,
        "mae": mae,
        "success": bool(best.success),
        "predictions": dict(zip(observed_names, preds)),
    }


def fit_si(t, cumulative_confirmed, N):
    """Fit the SI model (effective transmission rate) to cumulative confirmed cases."""
    t = np.asarray(t, dtype=float)
    cum = np.asarray(cumulative_confirmed, dtype=float)
    _check_series(t, cum)
    N = float(N)
    i0 = max(cum[0], 1.0)
    y0 = np.array([N - i0, i0])
    bounds = (np.array([1e-6]), np.array([5.0]))
    guesses = [[0.05], [0.2], [0.5]]
    return _fit_model("SI", _si_rhs, y0, guesses, bounds, ["beta_eff"], t,
                      ["cumulative_confirmed"], [cum],
                      lambda Y: [N - Y[0]], N)


def fit_sir(t, active_infectious, removed, N):
    """Fit the SIR model (beta, gamma) to active infectious and removed counts."""
    t = np.asarray(t, dtype=float)
    infected = np.asarray(active_infectious, dtype=float)
    recovered = np.asarray(removed, dtype=float)
    _check_series(t, infected, recovered)
    N = float(N)
    i0 = max(infected[0], 1.0)
    r0 = max(recovered[0], 0.0)
    y0 = np.array([N - i0 - r0, i0, r0])
    bounds = (np.array([1e-6, 1e-6]), np.array([10.0, 5.0]))
    guesses = [[0.2, 0.05], [0.5, 0.1], [1.0, 0.2], [0.3, 0.3]]
    return _fit_model("SIR", _sir_rhs, y0, guesses, bounds, ["beta", "gamma"], t,
                      ["I", "R"], [infected, recovered],
                      lambda Y: [Y[1], Y[2]], N)


def fit_seir(t, active_infectious, removed, N):
    """Fit the SEIR model (beta, sigma, gamma) to active infectious and removed counts."""
    t = np.asarray(t, dtype=float)
    infected = np.asarray(active_infectious, dtype=float)
    recovered = np.asarray(removed, dtype=float)
    _check_series(t, infected, recovered)
    N = float(N)
    i0 = max(infected[0], 1.0)
    r0 = max(recovered[0], 0.0)
    y0 = np.array([N - i0 - r0, 0.0, i0, r0])
    bounds = (np.array([1e-6, 1e-3, 1e-6]), np.array([10.0, 5.0, 5.0]))
    guesses = [[0.5, 0.2, 0.1], [0.8, 0.3, 0.2], [0.3, 0.1, 0.05]]
    return _fit_model("SEIR", _seir_rhs, y0, guesses, bounds, ["beta", "sigma", "gamma"], t,
                      ["I", "R"], [infected, recovered],
                      lambda Y: [Y[2], Y[3]], N)


def write_parameter_report(results, path):
    """Write fitted parameter values, standard errors and fit statistics to a text file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Parameter estimation results", "=" * 60]
    for res in results:
        lines.append(f"Model: {res['model']}")
        for name, value in res["parameters"].items():
            se = res["std_errors"][name]
            lines.append(f"  {name} = {value:.6g} (standard error {se:.3g})")
        if res["model"] == "SIR" and res["parameters"].get("gamma", 0) > 0:
            r0 = res["parameters"]["beta"] / res["parameters"]["gamma"]
            lines.append(f"  R0 = beta/gamma = {r0:.4f}")
        lines.append(f"  RMSE = {res['rmse']:.4f}")
        lines.append(f"  MAE  = {res['mae']:.4f}")
        lines.append(f"  converged = {res['success']}")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
