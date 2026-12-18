"""Parameter estimation for SI, SIR and SEIR models fitted to daily epidemic data."""

import os

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares


def _si_rhs(t, y, beta, N):
    S, I = y
    new = beta * S * I / N
    return [-new, new]


def _sir_rhs(t, y, beta, gamma, N):
    S, I, R = y
    new = beta * S * I / N
    return [-new, new - gamma * I, gamma * I]


def _seir_rhs(t, y, beta, sigma, gamma, N):
    S, E, I, R = y
    new = beta * S * I / N
    return [-new, new - sigma * E, sigma * E - gamma * I, gamma * I]


def _integrate(rhs, y0, n_days, args):
    """Integrate an ODE system sampled at the observation days.

    Returns an array of shape (n_states, n_days), or None if the solver fails.
    """
    t_eval = np.arange(n_days, dtype=float)
    try:
        sol = solve_ivp(
            rhs, (0.0, float(n_days - 1)), y0, t_eval=t_eval, args=args,
            method="LSODA", rtol=1e-6, atol=1.0,
        )
    except (ValueError, FloatingPointError, ArithmeticError):
        return None
    if not sol.success or sol.y.shape[1] != n_days or not np.all(np.isfinite(sol.y)):
        return None
    return sol.y


def _least_squares_fit(predict, observed, x0, lower, upper, names):
    """Fit parameters by bounded least squares on scaled residuals.

    Returns a dict with fitted values, standard errors (from the Jacobian),
    per-series RMSE and MAE, convergence information and the predictions.
    """
    observed = [np.asarray(o, dtype=float) for o in observed]
    scales = [max(float(np.max(np.abs(o))), 1.0) for o in observed]
    n_res = sum(o.size for o in observed)

    def residuals(theta):
        preds = predict(theta)
        if preds is None:
            return np.full(n_res, 1e3)
        return np.concatenate([(p - o) / s for p, o, s in zip(preds, observed, scales)])

    result = least_squares(
        residuals, np.asarray(x0, dtype=float),
        bounds=(np.asarray(lower, float), np.asarray(upper, float)),
        x_scale="jac", max_nfev=500,
    )
    theta = result.x
    dof = max(n_res - theta.size, 1)
    sigma2 = float(np.sum(result.fun ** 2)) / dof
    try:
        cov = np.linalg.pinv(result.jac.T @ result.jac) * sigma2
        stderr = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        stderr = np.full(theta.size, np.nan)

    preds = predict(theta)
    if preds is None:
        preds = [np.full(o.size, np.nan) for o in observed]
    preds = [np.asarray(p, dtype=float) for p in preds]
    rmse = [float(np.sqrt(np.mean((p - o) ** 2))) for p, o in zip(preds, observed)]
    mae = [float(np.mean(np.abs(p - o))) for p, o in zip(preds, observed)]

    return {
        "parameters": {n: float(v) for n, v in zip(names, theta)},
        "stderr": {n: float(v) for n, v in zip(names, stderr)},
        "rmse": rmse,
        "mae": mae,
        "cost": float(result.cost),
        "success": bool(result.success),
        "message": str(result.message),
        "predictions": preds,
    }


def _check_length(*arrays):
    lengths = {len(a) for a in arrays}
    if len(lengths) != 1:
        raise ValueError("all input series must have the same length")
    if lengths.pop() < 3:
        raise ValueError("at least 3 observations are required for parameter estimation")


def fit_si(S, I, N) -> dict:
    """Fit the SI model (effective transmission rate beta) to daily infected counts."""
    S = np.asarray(S, dtype=float)
    I = np.asarray(I, dtype=float)
    _check_length(S, I)
    n = len(I)

    def predict(theta):
        sol = _integrate(_si_rhs, [S[0], max(I[0], 1.0)], n, (theta[0], N))
        return None if sol is None else [sol[1]]

    fit = _least_squares_fit(predict, [I], [0.3], [1e-4], [5.0], ["beta"])
    fit["derived"] = {}
    return fit


def fit_sir(S, I, R, N) -> dict:
    """Fit the SIR model (beta, gamma) to daily infected and cumulative removed counts."""
    S = np.asarray(S, dtype=float)
    I = np.asarray(I, dtype=float)
    R = np.asarray(R, dtype=float)
    _check_length(S, I, R)
    n = len(I)

    def predict(theta):
        sol = _integrate(
            _sir_rhs, [S[0], max(I[0], 1.0), R[0]], n, (theta[0], theta[1], N)
        )
        return None if sol is None else [sol[1], sol[2]]

    fit = _least_squares_fit(
        predict, [I, R], [0.3, 0.1], [1e-4, 1e-4], [5.0, 2.0], ["beta", "gamma"]
    )
    gamma = fit["parameters"]["gamma"]
    beta = fit["parameters"]["beta"]
    fit["derived"] = {"R0": beta / gamma if gamma > 0 else float("inf")}
    return fit


def fit_seir(S, E, I, R, N) -> dict:
    """Fit the SEIR model (beta, sigma, gamma) to daily infected and removed counts."""
    S = np.asarray(S, dtype=float)
    E = np.asarray(E, dtype=float)
    I = np.asarray(I, dtype=float)
    R = np.asarray(R, dtype=float)
    _check_length(S, E, I, R)
    n = len(I)

    def predict(theta):
        sol = _integrate(
            _seir_rhs, [S[0], max(E[0], 0.0), max(I[0], 1.0), R[0]], n,
            (theta[0], theta[1], theta[2], N),
        )
        return None if sol is None else [sol[2], sol[3]]

    fit = _least_squares_fit(
        predict, [I, R], [0.3, 0.2, 0.1], [1e-4, 1e-3, 1e-4], [5.0, 2.0, 2.0],
        ["beta", "sigma", "gamma"],
    )
    p = fit["parameters"]
    fit["derived"] = {"R0": p["beta"] / p["gamma"] if p["gamma"] > 0 else float("inf")}
    return fit


def estimate_all(S, E, I, R, N) -> dict:
    """Run all estimators. Returns dict with keys 'SI', 'SIR', 'SEIR'."""
    return {
        "SI": fit_si(S, I, N),
        "SIR": fit_sir(S, I, R, N),
        "SEIR": fit_seir(S, E, I, R, N),
    }


def format_estimation_report(estimates, N, n_obs) -> list:
    """Build the text lines of the parameter estimation report."""
    lines = [
        "Parameter estimation results",
        f"Population N = {N:,.0f}",
        f"Number of daily observations = {n_obs}",
        "",
    ]
    for name in ("SI", "SIR", "SEIR"):
        est = estimates[name]
        lines.append(f"Model: {name}")
        lines.append(f"  converged: {est['success']} ({est['message']})")
        for param, value in est["parameters"].items():
            se = est["stderr"][param]
            rel = abs(se / value) * 100 if value != 0 and np.isfinite(se) else float("nan")
            lines.append(
                f"  {param} = {value:.6f} +/- {se:.6f} (relative error {rel:.2f}%)"
            )
        for label, rmse, mae in zip(
            ("I" if name == "SI" else "I", "R"), est["rmse"], est["mae"]
        ):
            lines.append(f"  fit error on {label}: RMSE = {rmse:.4f}, MAE = {mae:.4f}")
        for key, value in est["derived"].items():
            lines.append(f"  derived {key} = {value:.4f}")
        lines.append("")
    return lines


def write_estimation_report(path, estimates, N, n_obs) -> str:
    """Write output/results/parameter_estimation.txt."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    lines = format_estimation_report(estimates, N, n_obs)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return path
