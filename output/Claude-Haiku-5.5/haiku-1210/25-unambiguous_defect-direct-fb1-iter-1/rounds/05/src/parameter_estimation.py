"""Least-squares parameter estimation for SI, SIR and SEIR models."""

import logging
import os

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

logger = logging.getLogger(__name__)

MODEL_SPECS = {
    "SI": {"params": ["beta"], "x0": [0.05], "lower": [1e-6], "upper": [5.0],
           "states": ["S", "I"], "fit": ["I"]},
    "SIR": {"params": ["beta", "gamma"], "x0": [0.2, 0.1],
            "lower": [1e-6, 1e-6], "upper": [5.0, 5.0],
            "states": ["S", "I", "R"], "fit": ["I", "R"]},
    "SEIR": {"params": ["beta", "sigma", "gamma"], "x0": [0.3, 0.2, 0.1],
             "lower": [1e-6, 1e-3, 1e-3], "upper": [5.0, 2.0, 2.0],
             "states": ["S", "E", "I", "R"], "fit": ["I", "R"]},
}
# Multi-start factors applied to the initial guesses to reduce local-minimum risk.
START_SCALES = (1.0, 0.5, 2.0)
PENALTY = 1e3


def _rhs(model, p, population):
    """Return the ODE right-hand side for a model with parameter vector p."""
    if model == "SI":
        beta = p[0]

        def f(t, y):
            flow = beta * y[0] * y[1] / population
            return [-flow, flow]
    elif model == "SIR":
        beta, gamma = p

        def f(t, y):
            flow = beta * y[0] * y[1] / population
            return [-flow, flow - gamma * y[1], gamma * y[1]]
    else:
        beta, sigma, gamma = p

        def f(t, y):
            s, e, i, _ = y
            flow = beta * s * i / population
            return [-flow, flow - sigma * e, sigma * e - gamma * i, gamma * i]
    return f


def simulate(model, params, y0, t_eval, population):
    """Integrate the model; returns array (n_states, len(t_eval)) or None on failure."""
    try:
        sol = solve_ivp(_rhs(model, params, population),
                        (float(t_eval[0]), float(t_eval[-1])), y0,
                        t_eval=t_eval, method="LSODA", rtol=1e-6, atol=1e-3)
    except (ValueError, FloatingPointError, OverflowError) as exc:
        logger.debug("Integration failed for params %s: %s", params, exc)
        return None
    if not sol.success or sol.y.shape[1] != len(t_eval):
        return None
    return sol.y


def _residuals(p, model, t, y0, observed, population, scales):
    """Scaled residuals between model output and observed I and R (or I only)."""
    spec = MODEL_SPECS[model]
    expected = len(t) * len(spec["fit"])
    y = simulate(model, p, y0, t, population)
    if y is None:
        return np.full(expected, PENALTY)
    parts = [(y[spec["states"].index(var)] - observed[var]) / scales[var]
             for var in spec["fit"]]
    return np.nan_to_num(np.concatenate(parts), nan=PENALTY,
                         posinf=PENALTY, neginf=-PENALTY)


def _standard_errors(jac, residuals, n_params):
    """Approximate standard errors from the Gauss-Newton covariance estimate."""
    dof = max(len(residuals) - n_params, 1)
    scale = float(np.sum(residuals ** 2)) / dof
    try:
        cov = np.linalg.pinv(jac.T @ jac) * scale
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except (np.linalg.LinAlgError, ValueError):
        return np.full(n_params, np.nan)


def fit_model(model, t, observed, y0, population):
    """Fit one model to the observed series using multi-start least squares.

    Returns a dict with fitted parameters, standard errors, R0 (SIR/SEIR),
    in-sample predictions and error metrics.
    """
    if model not in MODEL_SPECS:
        raise ValueError(f"unknown model {model!r}")
    spec = MODEL_SPECS[model]
    lower = np.array(spec["lower"], dtype=float)
    upper = np.array(spec["upper"], dtype=float)
    scales = {var: max(float(np.max(np.abs(observed[var]))), 1.0) for var in spec["fit"]}

    best = None
    for factor in START_SCALES:
        x0 = np.clip(np.array(spec["x0"], dtype=float) * factor, lower, upper)
        try:
            res = least_squares(
                _residuals, x0, bounds=(lower, upper),
                args=(model, t, y0, observed, population, scales),
                method="trf", x_scale="jac", max_nfev=500)
        except (ValueError, RuntimeError) as exc:
            logger.warning("%s fit from start factor %.1f failed: %s", model, factor, exc)
            continue
        if best is None or res.cost < best.cost:
            best = res
    if best is None:
        return {"model": model, "message": "all optimisation starts failed"}

    params = best.x
    y = simulate(model, params, y0, t, population)
    if y is None:
        return {"model": model, "message": "final simulation failed"}

    predictions = {var: y[spec["states"].index(var)] for var in spec["fit"]}
    metrics = {}
    for var in spec["fit"]:
        err = predictions[var] - observed[var]
        mse = float(np.mean(err ** 2))
        metrics[var] = {"mse": mse, "mae": float(np.mean(np.abs(err))),
                        "rmse": float(np.sqrt(mse))}
    std_errors = _standard_errors(best.jac, best.fun, len(params))
    named = dict(zip(spec["params"], (float(v) for v in params)))
    named_se = dict(zip(spec["params"], (float(v) for v in std_errors)))
    r0 = None
    if "gamma" in named and named["gamma"] > 0:
        r0 = named["beta"] / named["gamma"]
    return {
        "model": model,
        "success": bool(best.success),
        "message": str(best.message),
        "params": named,
        "std_errors": named_se,
        "R0": r0,
        "cost": float(best.cost),
        "predictions": predictions,
        "metrics": metrics,
        "time": np.asarray(t, dtype=float),
    }


def estimate_all(series, population):
    """Fit SI, SIR and SEIR models to the daily series dict (t, S, E, I, R)."""
    t = np.asarray(series["t"], dtype=float)
    if len(t) < 3:
        raise ValueError("at least three observations are required for fitting")
    observed = {"I": np.asarray(series["I"], dtype=float),
                "R": np.asarray(series["R"], dtype=float)}
    init = {name: float(np.asarray(series[name], dtype=float)[0])
            for name in ("S", "E", "I", "R")}
    results = {}
    for model, spec in MODEL_SPECS.items():
        y0 = [init[state] for state in spec["states"]]
        try:
            results[model] = fit_model(model, t, observed, y0, population)
        except Exception as exc:  # keep the other fits usable
            logger.exception("Fit of %s failed", model)
            results[model] = {"model": model, "message": str(exc)}
    return results


def _format_param(name, value, error):
    return f"{name} = {value:.6g} (standard error {error:.3g})"


def write_estimation_report(estimates, path):
    """Write fitted parameter values, standard errors and fit errors to a text file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lines = ["Parameter estimation results",
             "Least-squares fit to Hubei COVID-19 daily active cases (I) and "
             "cumulative removals (R).",
             "Note: for SI and SEIR the fitted beta is the effective rate r*beta.",
             ""]
    for model, est in estimates.items():
        lines.append(f"[{model}]")
        if "params" not in est:
            lines.append(f"status: fit failed ({est.get('message', 'unknown error')})")
            lines.append("")
            continue
        lines.append("status: " + ("converged" if est["success"] else "did not converge")
                     + f" ({est['message']})")
        for name, value in est["params"].items():
            lines.append("  " + _format_param(name, value, est["std_errors"][name]))
        if est.get("R0") is not None:
            lines.append(f"  R0 = beta/gamma = {est['R0']:.6g}")
        lines.append(f"  objective cost = {est['cost']:.6g}")
        for var, m in est["metrics"].items():
            lines.append(f"  fit error {var}: MSE={m['mse']:.4g}, MAE={m['mae']:.4g}, "
                         f"RMSE={m['rmse']:.4g}")
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    logger.info("Parameter estimation report written to %s", path)
    return path
