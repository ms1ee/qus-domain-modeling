"""Parameter estimation for the SI, SIR and SEIR models fitted to observed data.

All models are fitted by bounded nonlinear least squares on the observed daily
infectious counts. The estimated transmission parameter ``beta_eff`` equals
beta * r for SI and SEIR (contact rate times transmission probability) and beta
for SIR.
"""

import logging

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

logger = logging.getLogger(__name__)

MODEL_NAMES = ("SI", "SIR", "SEIR")

PARAMETER_SPECS = {
    "SI": {
        "names": ("beta_eff",), "x0": (0.1,), "lower": (1e-6,), "upper": (5.0,),
        "state": ("S", "I"),
    },
    "SIR": {
        "names": ("beta_eff", "gamma"), "x0": (0.3, 0.1),
        "lower": (1e-6, 1e-6), "upper": (5.0, 5.0), "state": ("S", "I", "R"),
    },
    "SEIR": {
        "names": ("beta_eff", "sigma", "gamma"), "x0": (0.3, 0.2, 0.1),
        "lower": (1e-6, 1e-6, 1e-6), "upper": (5.0, 5.0, 5.0),
        "state": ("S", "E", "I", "R"),
    },
}


def _make_rhs(model, params, population):
    """Build the ODE right-hand side for a model with the given parameters."""
    n = float(population)
    if model == "SI":
        k = params[0]

        def rhs(_t, y):
            new = k * y[0] * y[1] / n
            return [-new, new]
    elif model == "SIR":
        beta, gamma = params[0], params[1]

        def rhs(_t, y):
            new = beta * y[0] * y[1] / n
            return [-new, new - gamma * y[1], gamma * y[1]]
    else:
        beta, sigma, gamma = params[0], params[1], params[2]

        def rhs(_t, y):
            new = beta * y[0] * y[2] / n
            return [-new, new - sigma * y[1], sigma * y[1] - gamma * y[2], gamma * y[2]]
    return rhs


def simulate(model, params, y0, n_points, population):
    """Integrate a model at daily resolution; returns array (n_points, n_states)."""
    rhs = _make_rhs(model, params, population)
    t_eval = np.arange(n_points, dtype=float)
    sol = solve_ivp(
        rhs, (0.0, float(n_points - 1)), y0, t_eval=t_eval,
        method="LSODA", rtol=1e-6, atol=1e-3,
    )
    if not sol.success or sol.y.shape[1] != n_points:
        raise RuntimeError(f"ODE integration failed: {sol.message}")
    return np.clip(sol.y.T, 0.0, None)


def fit_model(model, data, population, n_train=None):
    """Fit one model to the first ``n_train`` rows of ``data`` (columns S, E, I, R).

    Returns a dictionary with fitted parameters, standard errors, R0, the
    in-sample RMSE of infected counts, and the full-length prediction array
    (predicted from the first data row).
    """
    model = model.upper()
    if model not in PARAMETER_SPECS:
        raise ValueError(f"unknown model {model!r}")
    spec = PARAMETER_SPECS[model]
    total = len(data)
    n_train = total if n_train is None else int(n_train)
    if n_train < 5 or n_train > total:
        raise ValueError(f"training window must contain between 5 and {total} points")

    state_names = spec["state"]
    i_idx = state_names.index("I")
    y0 = [float(data.iloc[0][name]) for name in state_names]
    observed = data["I"].to_numpy(dtype=float)[:n_train]
    scale = max(1.0, float(np.max(np.abs(observed))))

    def residuals(p):
        try:
            pred = simulate(model, p, y0, n_train, population)[:, i_idx]
        except (RuntimeError, ValueError, FloatingPointError):
            return np.full(n_train, 1e3)
        return (pred - observed) / scale

    fit = least_squares(
        residuals, np.array(spec["x0"], dtype=float),
        bounds=(np.array(spec["lower"]), np.array(spec["upper"])),
    )
    params = np.asarray(fit.x, dtype=float)
    dof = max(1, n_train - len(params))
    sigma2 = float(np.sum(fit.fun ** 2)) / dof
    try:
        cov = np.linalg.pinv(fit.jac.T @ fit.jac) * sigma2
        std = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except (np.linalg.LinAlgError, ValueError):
        std = np.full(len(params), np.nan)

    prediction = simulate(model, params, y0, total, population)
    rmse = float(np.sqrt(np.mean((prediction[:n_train, i_idx] - observed) ** 2)))
    if model in ("SIR", "SEIR"):
        r0 = float(params[0] / params[-1])
    else:
        r0 = float("nan")
    names = spec["names"]
    return {
        "model": model,
        "parameter_names": list(names),
        "parameters": {name: float(v) for name, v in zip(names, params)},
        "std_errors": {name: float(s) for name, s in zip(names, std)},
        "R0": r0,
        "n_train": n_train,
        "rmse_infected": rmse,
        "success": bool(fit.success),
        "prediction": prediction,
        "observed_I": data["I"].to_numpy(dtype=float),
        "I_index": i_idx,
    }


def estimate_all(data, population):
    """Fit SI, SIR and SEIR to the full data set; failed fits are logged and skipped."""
    results = {}
    for name in MODEL_NAMES:
        try:
            results[name] = fit_model(name, data, population)
            logger.info("fitted %s: %s", name, results[name]["parameters"])
        except (RuntimeError, ValueError, np.linalg.LinAlgError) as exc:
            logger.error("parameter estimation for %s failed: %s", name, exc)
    return results


def format_estimates(results, population, n_points):
    """Return text lines describing fitted parameters, errors and fit quality."""
    lines = [
        "Parameter estimation results (least squares on daily infectious counts)",
        f"Population N = {population:,.0f}",
        f"Observations = {n_points} days",
        "Standard errors are asymptotic (Jacobian-based) estimates.",
        "",
    ]
    if not results:
        lines.append("No model could be fitted.")
    for name, res in results.items():
        lines.append(f"Model {name}")
        lines.append(f"  optimizer success      = {res['success']}")
        lines.append(f"  in-sample RMSE (I)     = {res['rmse_infected']:.4f}")
        for param, value in res["parameters"].items():
            error = res["std_errors"][param]
            lines.append(f"  {param:<22} = {value:.6f} +/- {error:.6f}")
        if np.isfinite(res["R0"]):
            lines.append(f"  R0 (beta_eff / gamma)  = {res['R0']:.4f}")
        lines.append("")
    return lines
