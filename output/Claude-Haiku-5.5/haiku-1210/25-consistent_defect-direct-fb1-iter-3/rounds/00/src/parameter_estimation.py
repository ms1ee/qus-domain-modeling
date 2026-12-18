"""Parameter estimation for SI, SIR and SEIR models fitted to observed data."""

import logging

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares

logger = logging.getLogger("epidemic.estimation")


def _si_rhs(y, t, beta_eff, n):
    s, i = y
    new = beta_eff * s * i / n
    return [-new, new]


def _sir_rhs(y, t, beta, gamma, n):
    s, i, _ = y
    new = beta * s * i / n
    return [-new, new - gamma * i, gamma * i]


def _seir_rhs(y, t, beta, sigma, gamma, n):
    s, e, i, _ = y
    new = beta * s * i / n
    return [-new, new - sigma * e, sigma * e - gamma * i, gamma * i]


def si_trajectory(beta_eff, population, s0, i0, n_days):
    """Predicted S and I for days 0..n_days-1."""
    t = np.arange(n_days, dtype=float)
    sol = odeint(_si_rhs, [s0, i0], t, args=(beta_eff, population))
    return {"S": sol[:, 0], "I": sol[:, 1]}


def sir_trajectory(beta, gamma, population, s0, i0, r0, n_days):
    """Predicted S, I, R for days 0..n_days-1."""
    t = np.arange(n_days, dtype=float)
    sol = odeint(_sir_rhs, [s0, i0, r0], t, args=(beta, gamma, population))
    return {"S": sol[:, 0], "I": sol[:, 1], "R": sol[:, 2]}


def seir_trajectory(beta, sigma, gamma, population, s0, e0, i0, r0, n_days):
    """Predicted S, E, I, R for days 0..n_days-1."""
    t = np.arange(n_days, dtype=float)
    sol = odeint(_seir_rhs, [s0, e0, i0, r0], t,
                 args=(beta, sigma, gamma, population))
    return {"S": sol[:, 0], "E": sol[:, 1], "I": sol[:, 2], "R": sol[:, 3]}


def _least_squares_fit(residual_fn, starts, lower, upper):
    """Multi-start bounded least squares. Returns (result, standard_errors)."""
    lower = np.asarray(lower, dtype=float)
    upper = np.asarray(upper, dtype=float)
    best = None
    for x0 in starts:
        x0 = np.clip(np.asarray(x0, dtype=float), lower + 1e-9, upper - 1e-9)
        try:
            res = least_squares(residual_fn, x0, bounds=(lower, upper))
        except (ValueError, FloatingPointError, RuntimeError) as exc:
            logger.warning("optimizer failed from start %s: %s", x0, exc)
            continue
        if not np.isfinite(res.cost):
            continue
        if best is None or res.cost < best.cost:
            best = res
    if best is None:
        raise RuntimeError("parameter estimation failed for all starting points")
    dof = max(len(best.fun) - len(best.x), 1)
    s2 = 2.0 * best.cost / dof
    try:
        cov = np.linalg.pinv(best.jac.T @ best.jac) * s2
        std_errors = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        std_errors = np.full(len(best.x), np.nan)
    return best, std_errors


def _error_metrics(observed, predicted):
    diff = np.asarray(predicted, float) - np.asarray(observed, float)
    mse = float(np.mean(diff ** 2))
    return {"MSE": mse, "MAE": float(np.mean(np.abs(diff))), "RMSE": float(np.sqrt(mse))}


def _summarize(names, values, errors, i_obs, i_pred, res, extra=None):
    out = {
        "params": dict(zip(names, [float(v) for v in values])),
        "std_errors": dict(zip(names, [float(e) for e in errors])),
        "predicted_I": np.asarray(i_pred, dtype=float),
        "cost": float(res.cost),
        "converged": bool(res.success),
    }
    out.update(_error_metrics(i_obs, i_pred))
    if extra:
        out.update(extra)
    return out


def _initial_conditions(series):
    return (float(series["S"][0]), float(series["E"][0]),
            float(series["I"][0]), float(series["R"][0]))


def fit_si(series, population):
    """Fit the effective contact rate beta_eff = beta * r of the SI model to I."""
    i_obs = np.asarray(series["I"], dtype=float)
    n = len(i_obs)
    s0, _, i0, _ = _initial_conditions(series)
    scale = max(float(np.max(i_obs)), 1.0)

    def residuals(p):
        pred = si_trajectory(p[0], population, s0, i0, n)["I"]
        return (pred - i_obs) / scale

    starts = [[0.01], [0.1], [1.0]]
    res, se = _least_squares_fit(residuals, starts, [1e-8], [5.0])
    pred = si_trajectory(res.x[0], population, s0, i0, n)["I"]
    return _summarize(["beta_eff"], res.x, se, i_obs, pred, res)


def fit_sir(series, population):
    """Fit beta and gamma of the SIR model to the active infectious counts."""
    i_obs = np.asarray(series["I"], dtype=float)
    n = len(i_obs)
    s0, _, i0, r0 = _initial_conditions(series)
    scale = max(float(np.max(i_obs)), 1.0)

    def residuals(p):
        pred = sir_trajectory(p[0], p[1], population, s0, i0, r0, n)["I"]
        return (pred - i_obs) / scale

    starts = [[b, g] for b in (0.1, 0.5, 1.0) for g in (0.05, 0.2)]
    res, se = _least_squares_fit(residuals, starts, [1e-6, 1e-6], [5.0, 5.0])
    beta, gamma = float(res.x[0]), float(res.x[1])
    pred = sir_trajectory(beta, gamma, population, s0, i0, r0, n)["I"]
    r0_num = beta / gamma if gamma > 0 else float("inf")
    return _summarize(["beta", "gamma"], res.x, se, i_obs, pred, res,
                      extra={"R0": r0_num})


def fit_seir(series, population):
    """Fit beta, sigma and gamma of the SEIR model to the active infectious counts."""
    i_obs = np.asarray(series["I"], dtype=float)
    n = len(i_obs)
    s0, e0, i0, r0 = _initial_conditions(series)
    scale = max(float(np.max(i_obs)), 1.0)

    def residuals(p):
        pred = seir_trajectory(p[0], p[1], p[2], population, s0, e0, i0, r0, n)["I"]
        return (pred - i_obs) / scale

    starts = [[b, s, g] for b in (0.2, 0.6) for s in (0.1, 0.3) for g in (0.05, 0.2)]
    res, se = _least_squares_fit(residuals, starts, [1e-6, 1e-3, 1e-6], [5.0, 5.0, 5.0])
    beta, sigma, gamma = (float(v) for v in res.x)
    pred = seir_trajectory(beta, sigma, gamma, population, s0, e0, i0, r0, n)["I"]
    r0_num = beta / gamma if gamma > 0 else float("inf")
    return _summarize(["beta", "sigma", "gamma"], res.x, se, i_obs, pred, res,
                      extra={"R0": r0_num})


def run_parameter_estimation(series, population):
    """Fit SI, SIR and SEIR models. Returns {"SI": ..., "SIR": ..., "SEIR": ...}."""
    if len(series["I"]) < 3:
        raise ValueError("at least three observations are required for estimation")
    return {
        "SI": fit_si(series, population),
        "SIR": fit_sir(series, population),
        "SEIR": fit_seir(series, population),
    }


def write_estimation_report(path, estimates, population, n_days):
    """Write fitted parameters, standard errors and errors to a text file."""
    lines = [
        "Parameter estimation results (Hubei Province COVID-19 data)",
        f"Population N = {population}",
        f"Observed days = {n_days}",
        "Fitted variable: active infectious cases I(t)",
        "",
    ]
    for name in ("SI", "SIR", "SEIR"):
        est = estimates[name]
        lines.append(f"[{name} model]")
        for param, value in est["params"].items():
            se = est["std_errors"][param]
            lines.append(f"  {param} = {value:.6f} +/- {se:.6f}")
        if "R0" in est:
            lines.append(f"  R0 (beta/gamma) = {est['R0']:.4f}")
        lines.append(f"  MSE = {est['MSE']:.4f}")
        lines.append(f"  MAE = {est['MAE']:.4f}")
        lines.append(f"  RMSE = {est['RMSE']:.4f}")
        lines.append(f"  optimizer converged = {est['converged']}")
        lines.append("")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    return path
