"""Parameter estimation for the SIR and SEIR models using observed data."""

import logging
from pathlib import Path

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares, minimize

logger = logging.getLogger(__name__)

RESIDUAL_SCALE = 1000.0
SIR_NAMES = ("beta", "gamma")
SEIR_NAMES = ("beta", "sigma", "gamma")


def _observed_arrays(compartments):
    """Extract the S, E, I, R columns as float arrays."""
    return {key: compartments[key].to_numpy(dtype=float) for key in ("S", "E", "I", "R")}


def _scale(residual, population):
    """Normalise residuals by the population so the optimiser is well scaled."""
    scaled = residual / population * RESIDUAL_SCALE
    return np.nan_to_num(scaled, nan=1e3, posinf=1e3, neginf=-1e3)


def _sir_rhs(state, _t, beta, gamma, population):
    """Right-hand side of the SIR equations."""
    susceptible, infected, _ = state
    new_cases = beta * susceptible * infected / population
    return [-new_cases, new_cases - gamma * infected, gamma * infected]


def _seir_rhs(state, _t, beta, sigma, gamma, population):
    """Right-hand side of the SEIR equations."""
    susceptible, exposed, infected, _ = state
    new_cases = beta * susceptible * infected / population
    return [
        -new_cases,
        new_cases - sigma * exposed,
        sigma * exposed - gamma * infected,
        gamma * infected,
    ]


def _sir_residuals(params, obs, population):
    """Residuals of the SIR fit on I and R."""
    beta, gamma = params
    t = np.arange(obs["I"].size, dtype=float)
    y0 = [population - obs["I"][0] - obs["R"][0], obs["I"][0], obs["R"][0]]
    sol = odeint(_sir_rhs, y0, t, args=(beta, gamma, population))
    residual = np.concatenate([sol[:, 1] - obs["I"], sol[:, 2] - obs["R"]])
    return _scale(residual, population)


def _seir_residuals(params, obs, population):
    """Residuals of the SEIR fit on E, I and R."""
    beta, sigma, gamma = params
    t = np.arange(obs["I"].size, dtype=float)
    y0 = [
        population - obs["E"][0] - obs["I"][0] - obs["R"][0],
        obs["E"][0],
        obs["I"][0],
        obs["R"][0],
    ]
    sol = odeint(_seir_rhs, y0, t, args=(beta, sigma, gamma, population))
    residual = np.concatenate([
        sol[:, 1] - obs["E"],
        sol[:, 2] - obs["I"],
        sol[:, 3] - obs["R"],
    ])
    return _scale(residual, population)


def _optimize(residual_fn, starts, lower, upper):
    """Fit with several least-squares starts, then refine with Nelder-Mead.

    Returns:
        (parameters, sum of squared scaled residuals, method name)
    """
    best = None
    for start in starts:
        try:
            result = least_squares(
                residual_fn, np.asarray(start, dtype=float),
                bounds=(lower, upper), method="trf", max_nfev=500,
            )
        except Exception as exc:  # noqa: BLE001 - try the next start
            logger.warning("least_squares start %s failed: %s", start, exc)
            continue
        if best is None or result.cost < best.cost:
            best = result
    if best is None:
        raise RuntimeError("parameter optimisation failed for all starting points")

    x = np.asarray(best.x, dtype=float)
    sse = float(np.sum(best.fun ** 2))
    method = "least_squares (trf)"
    bounds = list(zip(lower, upper))
    refined = minimize(
        lambda p: float(np.sum(residual_fn(p) ** 2)),
        x,
        method="Nelder-Mead",
        bounds=bounds,
        options={"maxiter": 2000, "xatol": 1e-9, "fatol": 1e-14},
    )
    if np.isfinite(refined.fun) and refined.fun < sse:
        x = np.asarray(refined.x, dtype=float)
        sse = float(refined.fun)
        method = "Nelder-Mead refinement"
    return x, sse, method


def _numerical_jacobian(fn, x, rel_step=1e-6):
    """Central-difference Jacobian of ``fn`` at ``x``."""
    base = fn(x)
    jac = np.empty((base.size, x.size))
    for i in range(x.size):
        step = rel_step * max(abs(x[i]), 1e-3)
        x_plus = x.copy()
        x_minus = x.copy()
        x_plus[i] += step
        x_minus[i] -= step
        jac[:, i] = (fn(x_plus) - fn(x_minus)) / (2.0 * step)
    return jac, base


def _standard_errors(fn, x):
    """Approximate standard errors from the Gauss-Newton covariance matrix."""
    jac, residual = _numerical_jacobian(fn, x)
    dof = max(residual.size - x.size, 1)
    scale = float(np.sum(residual ** 2)) / dof
    try:
        cov = scale * np.linalg.pinv(jac.T @ jac)
    except np.linalg.LinAlgError:
        return np.full(x.size, np.nan)
    return np.sqrt(np.clip(np.diag(cov), 0.0, None))


def _rmse_persons(sse, n_residuals, population):
    """Convert the scaled SSE back to a root-mean-square error in persons."""
    if n_residuals == 0:
        return float("nan")
    return float(np.sqrt(sse / n_residuals) * population / RESIDUAL_SCALE)


def fit_sir(compartments, population):
    """Estimate beta and gamma of the SIR model from observed S, I, R.

    Returns:
        dict with keys model, names, values, stderr, sse, rmse, method, R0.
        The fitted beta is the effective transmission coefficient.
    """
    obs = _observed_arrays(compartments)
    if obs["I"].size < 3:
        raise ValueError("at least 3 observations are required for SIR fitting")

    def residual_fn(params):
        return _sir_residuals(params, obs, population)

    x, sse, method = _optimize(
        residual_fn,
        starts=[(0.2, 0.05), (0.3, 0.1), (0.5, 0.2)],
        lower=np.array([0.0, 1e-6]),
        upper=np.array([5.0, 5.0]),
    )
    stderr = _standard_errors(residual_fn, x)
    beta, gamma = float(x[0]), float(x[1])
    n_res = 2 * obs["I"].size
    return {
        "model": "SIR",
        "names": SIR_NAMES,
        "values": [beta, gamma],
        "stderr": stderr.tolist(),
        "sse": sse,
        "rmse": _rmse_persons(sse, n_res, population),
        "n_observations": int(obs["I"].size),
        "method": method,
        "R0": beta / gamma if gamma > 0 else float("inf"),
    }


def fit_seir(compartments, population):
    """Estimate beta, sigma and gamma of the SEIR model from E, I, R.

    Returns:
        dict with keys model, names, values, stderr, sse, rmse, method, R0.
    """
    obs = _observed_arrays(compartments)
    if obs["I"].size < 3:
        raise ValueError("at least 3 observations are required for SEIR fitting")

    def residual_fn(params):
        return _seir_residuals(params, obs, population)

    x, sse, method = _optimize(
        residual_fn,
        starts=[(0.3, 0.2, 0.1), (0.5, 0.1, 0.1), (0.2, 0.3, 0.05)],
        lower=np.array([0.0, 1e-3, 1e-6]),
        upper=np.array([5.0, 5.0, 5.0]),
    )
    stderr = _standard_errors(residual_fn, x)
    beta, sigma, gamma = float(x[0]), float(x[1]), float(x[2])
    n_res = 3 * obs["I"].size
    return {
        "model": "SEIR",
        "names": SEIR_NAMES,
        "values": [beta, sigma, gamma],
        "stderr": stderr.tolist(),
        "sse": sse,
        "rmse": _rmse_persons(sse, n_res, population),
        "n_observations": int(obs["I"].size),
        "method": method,
        "R0": beta / gamma if gamma > 0 else float("inf"),
    }


def estimate_parameters(compartments, population):
    """Fit both SIR and SEIR models; returns {"SIR": fit, "SEIR": fit}."""
    return {
        "SIR": fit_sir(compartments, population),
        "SEIR": fit_seir(compartments, population),
    }


def fit_as_dict(estimate):
    """Return a fitted estimate as a {parameter name: value} dict."""
    return dict(zip(estimate["names"], estimate["values"]))


def write_estimation_report(estimates, path):
    """Write parameter estimates, standard errors and errors to a text file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Parameter estimation results",
        "============================",
        "Note: the fitted beta is the effective transmission coefficient "
        "(beta * contact rate) per day.",
        "",
    ]
    for name, est in estimates.items():
        lines.append(f"[{name}]")
        lines.append(f"method: {est['method']}")
        lines.append(f"observations: {est['n_observations']}")
        for param, value, err in zip(est["names"], est["values"], est["stderr"]):
            lines.append(f"{param} = {value:.6f} (std. error {err:.6g})")
        lines.append(f"basic reproduction number R0 = {est['R0']:.4f}")
        lines.append(f"sum of squared scaled residuals = {est['sse']:.6g}")
        lines.append(f"RMSE (persons) = {est['rmse']:.2f}")
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    logger.info("parameter estimation report written to %s", path)
    return path
