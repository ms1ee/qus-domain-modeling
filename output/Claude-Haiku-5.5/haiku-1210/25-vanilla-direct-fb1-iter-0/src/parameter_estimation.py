"""Parameter estimation for SI, SIR and SEIR models fitted to observed data.

Algorithms:
  * "least_squares": scipy.optimize.least_squares (bounded trust-region);
    standard errors from the Gauss-Newton covariance matrix.
  * "nelder-mead": scipy.optimize.minimize (derivative free); no standard errors.
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares, minimize

LOGGER = logging.getLogger(__name__)
METHODS = ("least_squares", "nelder-mead")
RATE_UPPER = 5.0
RATE_LOWER = 1e-6


# ----------------------------------------------------------------- curves
def _si_curve(params, t, population, i0):
    """Closed-form logistic solution of the SI model (dI/dt = b I (1 - I/N))."""
    beta = max(float(params[0]), 0.0)
    i0 = min(max(i0, 1.0), population - 1.0)
    return population * i0 / (i0 + (population - i0) * np.exp(-beta * t))


def _sir_curves(params, t, population, s0, i0, r0):
    beta, gamma = max(float(params[0]), 0.0), max(float(params[1]), 0.0)

    def rhs(y, _t):
        s, i, _r = y
        infection = beta * s * i / population
        return [-infection, infection - gamma * i, gamma * i]

    sol = odeint(rhs, [s0, i0, r0], t)
    return sol[:, 1], sol[:, 2]


def _seir_curves(params, t, population, s0, e0, i0, r0):
    beta, sigma, gamma = (max(float(p), 0.0) for p in params[:3])

    def rhs(y, _t):
        s, e, i, _r = y
        infection = beta * s * i / population
        return [-infection, infection - sigma * e, sigma * e - gamma * i, gamma * i]

    sol = odeint(rhs, [s0, e0, i0, r0], t)
    return sol[:, 1], sol[:, 2], sol[:, 3]


# ------------------------------------------------------------- optimisation
def _standard_errors(jac, residuals, n_params):
    """Standard errors from the Jacobian (None Jacobian -> NaN)."""
    if jac is None:
        return np.full(n_params, np.nan)
    dof = max(len(residuals) - n_params, 1)
    scale = float(np.sum(residuals ** 2) / dof)
    try:
        cov = np.linalg.pinv(jac.T @ jac) * scale
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        return np.full(n_params, np.nan)


def _fit_parameters(simulate, p0, lower, upper, observations, method):
    """Fit parameters so that simulated curves match the observations."""
    if method not in METHODS:
        raise ValueError(f"unknown estimation method {method!r}; choose from {METHODS}")
    obs = [np.asarray(o, dtype=float) for o in observations]
    scales = [max(float(np.max(np.abs(o))), 1.0) for o in obs]

    def residuals(p):
        preds = simulate(p)
        parts = [(np.asarray(pred, float) - o) / s for pred, o, s in zip(preds, obs, scales)]
        return np.nan_to_num(np.concatenate(parts))

    p0 = np.clip(np.asarray(p0, float), lower, upper)
    if method == "least_squares":
        res = least_squares(residuals, p0, bounds=(lower, upper), method="trf")
        params, fun, jac = res.x, res.fun, res.jac
        success, message = res.success, res.message
    else:
        def objective(p):
            return float(np.sum(residuals(np.clip(p, lower, upper)) ** 2))

        res = minimize(objective, p0, method="Nelder-Mead",
                       options={"maxiter": 4000, "xatol": 1e-8, "fatol": 1e-12})
        params = np.clip(res.x, lower, upper)
        fun, jac = residuals(params), None
        success, message = res.success, res.message
    se = _standard_errors(jac, fun, len(params))
    return params, se, bool(success), str(message)


def _estimate(model, names, p0, lower, upper, simulate, observations, method):
    """Run the fit and build a result dictionary."""
    params, se, success, message = _fit_parameters(
        simulate, p0, lower, upper, observations, method
    )
    predictions = simulate(params)
    pred_all = np.concatenate([np.asarray(p, float).ravel() for p in predictions])
    obs_all = np.concatenate([np.asarray(o, float).ravel() for o in observations])
    err = pred_all - obs_all
    values = {name: float(v) for name, v in zip(names, params)}
    result = {
        "model": model,
        "method": method,
        "parameters": values,
        "std_errors": {name: float(v) for name, v in zip(names, se)},
        "rmse": float(np.sqrt(np.mean(err ** 2))),
        "mae": float(np.mean(np.abs(err))),
        "success": success,
        "message": message,
        "n_points": int(obs_all.size),
    }
    if "beta" in values and "gamma" in values:
        result["R0"] = values["beta"] / values["gamma"] if values["gamma"] > 0 else float("nan")
    return result


# ------------------------------------------------------------------ fitters
def fit_si(time, i_obs, population, method="least_squares") -> dict:
    """Estimate the effective contact rate beta_eff = beta * r of the SI model."""
    t = np.asarray(time, dtype=float)
    i_obs = np.asarray(i_obs, dtype=float)
    i0 = max(float(i_obs[0]), 1.0)

    def simulate(p):
        return [_si_curve(p, t, population, i0)]

    return _estimate("SI", ["beta"], [0.2], [RATE_LOWER], [RATE_UPPER],
                     simulate, [i_obs], method)


def fit_sir(time, i_obs, r_obs, population, method="least_squares") -> dict:
    """Estimate beta and gamma of the SIR model from I(t) and R(t)."""
    t = np.asarray(time, dtype=float)
    i_obs = np.asarray(i_obs, dtype=float)
    r_obs = np.asarray(r_obs, dtype=float)
    i0 = max(float(i_obs[0]), 1.0)
    r0 = max(float(r_obs[0]), 0.0)
    s0 = population - i0 - r0
    if s0 <= 0:
        raise ValueError("initial susceptible count is not positive; check the data")

    def simulate(p):
        infected, removed = _sir_curves(p, t, population, s0, i0, r0)
        return [infected, removed]

    return _estimate("SIR", ["beta", "gamma"], [0.3, 0.1], [RATE_LOWER, RATE_LOWER],
                     [RATE_UPPER, RATE_UPPER], simulate, [i_obs, r_obs], method)


def fit_seir(time, e_obs, i_obs, r_obs, population, method="least_squares") -> dict:
    """Estimate beta, sigma and gamma of the SEIR model from E, I and R."""
    t = np.asarray(time, dtype=float)
    e_obs = np.asarray(e_obs, dtype=float)
    i_obs = np.asarray(i_obs, dtype=float)
    r_obs = np.asarray(r_obs, dtype=float)
    e0 = max(float(e_obs[0]), 0.0)
    i0 = max(float(i_obs[0]), 1.0)
    r0 = max(float(r_obs[0]), 0.0)
    s0 = population - e0 - i0 - r0
    if s0 <= 0:
        raise ValueError("initial susceptible count is not positive; check the data")

    def simulate(p):
        exposed, infected, removed = _seir_curves(p, t, population, s0, e0, i0, r0)
        return [exposed, infected, removed]

    return _estimate("SEIR", ["beta", "sigma", "gamma"], [0.3, 0.2, 0.1],
                     [RATE_LOWER] * 3, [RATE_UPPER] * 3, simulate,
                     [e_obs, i_obs, r_obs], method)


def estimate_all(time, e_obs, i_obs, r_obs, population, method="least_squares") -> dict:
    """Fit SI, SIR and SEIR; a failing fit is logged and omitted from the result."""
    if method not in METHODS:
        raise ValueError(f"unknown estimation method {method!r}; choose from {METHODS}")
    results = {}
    fitters = {
        "SI": lambda: fit_si(time, i_obs, population, method),
        "SIR": lambda: fit_sir(time, i_obs, r_obs, population, method),
        "SEIR": lambda: fit_seir(time, e_obs, i_obs, r_obs, population, method),
    }
    for name, fitter in fitters.items():
        try:
            results[name] = fitter()
            LOGGER.info("%s fit: %s", name, results[name]["parameters"])
        except (ValueError, RuntimeError, FloatingPointError) as exc:
            LOGGER.error("%s parameter estimation failed: %s", name, exc)
    return results


def write_parameter_estimation(results: dict, path) -> Path:
    """Write fitted values, standard errors and error metrics to a text file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Parameter estimation results", "=" * 28, ""]
    for name, res in results.items():
        lines.append(f"Model: {name} (method: {res['method']})")
        for key, value in res["parameters"].items():
            se = res["std_errors"].get(key, float("nan"))
            se_text = "n/a" if not np.isfinite(se) else f"{se:.6g}"
            lines.append(f"  {key} = {value:.6g} +/- {se_text} (standard error)")
        if "R0" in res:
            lines.append(f"  beta/gamma = {res['R0']:.6g}")
        lines.append(f"  RMSE = {res['rmse']:.6g}")
        lines.append(f"  MAE = {res['mae']:.6g}")
        lines.append(f"  converged = {res['success']} ({res['message']})")
        lines.append("")
    if not results:
        lines.append("No successful parameter estimation.")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
