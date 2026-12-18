"""Parameter estimation for SI, SIR and SEIR models fitted to observed data.

Two optimisation algorithms are available: bounded trust-region least squares
(scipy.optimize.least_squares) and bounded Nelder-Mead simplex.  Each is run
from several starting points and the best solution is kept.  Standard errors
come from the Jacobian of the residuals at the optimum.
"""

import logging
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares, minimize

from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

PENALTY = 1e6
METHODS = ("least_squares", "nelder-mead")
SI_BOUNDS = ([1e-6], [5.0])
SI_STARTS = [(0.001,), (0.005,), (0.02,)]
SIR_BOUNDS = ([1e-6, 1e-6], [5.0, 2.0])
SIR_STARTS = [(0.1, 0.05), (0.3, 0.1), (1.0, 0.3)]
SEIR_BOUNDS = ([1e-6, 1e-3, 1e-6], [5.0, 2.0, 2.0])
SEIR_STARTS = [(0.3, 0.1, 0.1), (0.6, 0.2, 0.1), (0.2, 0.05, 0.05)]


def _as_series(values):
    arr = np.asarray(values, dtype=float).ravel()
    if arr.size < 3:
        raise ValueError("at least 3 observations are required for parameter estimation")
    return arr


def _scale(values):
    m = float(np.max(np.abs(values)))
    return m if m > 0 else 1.0


def _numerical_jacobian(fun, x, eps=1e-6):
    """Forward-difference Jacobian of ``fun`` at ``x``."""
    x = np.asarray(x, dtype=float)
    f0 = fun(x)
    jac = np.zeros((f0.size, x.size))
    for j in range(x.size):
        h = eps * max(1.0, abs(x[j]))
        xp = x.copy()
        xp[j] += h
        jac[:, j] = (fun(xp) - f0) / h
    return jac


def _std_errors(jac, residuals, n_params):
    """Standard errors from the Gauss-Newton covariance estimate."""
    dof = max(residuals.size - n_params, 1)
    s2 = float(np.sum(residuals ** 2) / dof)
    try:
        cov = s2 * np.linalg.pinv(jac.T @ jac)
        return np.sqrt(np.maximum(np.diag(cov), 0.0))
    except np.linalg.LinAlgError:  # pragma: no cover - numerical edge case
        return np.full(n_params, np.nan)


def _fit(residual_fn, starts, bounds, method):
    """Run the chosen optimiser from every start and return the best fit."""
    if method not in METHODS:
        raise ValueError(f"unknown estimation method {method!r}; choose from {METHODS}")
    lower = np.asarray(bounds[0], dtype=float)
    upper = np.asarray(bounds[1], dtype=float)

    def sum_sq(p):
        return float(np.sum(residual_fn(p) ** 2))

    best = None
    for start in starts:
        x0 = np.clip(np.asarray(start, dtype=float), lower, upper)
        try:
            if method == "nelder-mead":
                opt = minimize(
                    sum_sq, x0, method="Nelder-Mead",
                    bounds=list(zip(lower, upper)),
                    options={"maxiter": 4000, "xatol": 1e-9, "fatol": 1e-12},
                )
                p = np.clip(opt.x, lower, upper)
                cost = float(opt.fun)
                ok = bool(opt.success)
            else:
                opt = least_squares(residual_fn, x0, bounds=(lower, upper))
                p = np.asarray(opt.x, dtype=float)
                cost = float(opt.cost) * 2.0
                ok = bool(opt.success)
        except Exception as exc:  # pragma: no cover - optimiser failure
            logger.warning("optimisation from %s failed: %s", start, exc)
            continue
        if best is None or cost < best[1]:
            best = (p, cost, ok)
    if best is None:
        raise RuntimeError("parameter estimation failed for all starting points")

    p, cost, ok = best
    residuals = residual_fn(p)
    jac = _numerical_jacobian(residual_fn, p)
    se = _std_errors(jac, residuals, p.size)
    return {"params": p, "cost": cost, "success": ok, "std_errors": se}


def _metrics(observed, predicted):
    err = np.asarray(predicted, dtype=float) - np.asarray(observed, dtype=float)
    return float(np.sqrt(np.mean(err ** 2))), float(np.mean(np.abs(err)))


def _ratio(a, b):
    return float(a / b) if b != 0 else float("inf")


def fit_si(I_obs, N, method="least_squares"):
    """Fit the effective transmission rate of the SI model (r = 1) to I(t)."""
    I_obs = _as_series(I_obs)
    n_days = I_obs.size - 1
    I0 = float(I_obs[0])
    scale_I = _scale(I_obs)

    def simulate(p):
        model = SIModel({"N": N, "beta": float(p[0]), "r": 1.0, "S0": N - I0, "I0": I0,
                         "days": n_days, "dt": 1.0})
        return model.run_simulation()

    def residuals(p):
        try:
            out = simulate(p)
        except ValueError:
            return np.full(I_obs.size, PENALTY)
        return (out["I"] - I_obs) / scale_I

    fit = _fit(residuals, SI_STARTS, SI_BOUNDS, method)
    beta = float(fit["params"][0])
    fitted = simulate(fit["params"])["I"]
    rmse, mae = _metrics(I_obs, fitted)
    return {
        "model": "SI",
        "method": method,
        "parameters": {"beta_eff": beta},
        "std_errors": {"beta_eff": float(fit["std_errors"][0])},
        "R0": None,
        "rmse_I": rmse, "mae_I": mae,
        "rmse_R": None, "mae_R": None,
        "cost": fit["cost"], "success": fit["success"],
        "fitted_I": fitted, "fitted_R": None,
    }


def fit_sir(I_obs, R_obs, N, method="least_squares"):
    """Fit beta and gamma of the SIR model to observed I(t) and R(t)."""
    I_obs = _as_series(I_obs)
    R_obs = _as_series(R_obs)
    if I_obs.size != R_obs.size:
        raise ValueError("I and R series must have the same length")
    n_days = I_obs.size - 1
    I0, R0 = float(I_obs[0]), float(R_obs[0])
    scale_I, scale_R = _scale(I_obs), _scale(R_obs)

    def simulate(p):
        model = SIRModel({"N": N, "beta": float(p[0]), "gamma": float(p[1]),
                          "S0": N - I0 - R0, "I0": I0, "R0": R0,
                          "days": n_days, "dt": 1.0})
        return model.run_simulation()

    def residuals(p):
        try:
            out = simulate(p)
        except ValueError:
            return np.full(2 * I_obs.size, PENALTY)
        return np.concatenate([(out["I"] - I_obs) / scale_I, (out["R"] - R_obs) / scale_R])

    fit = _fit(residuals, SIR_STARTS, SIR_BOUNDS, method)
    beta, gamma = (float(v) for v in fit["params"])
    out = simulate(fit["params"])
    rmse_I, mae_I = _metrics(I_obs, out["I"])
    rmse_R, mae_R = _metrics(R_obs, out["R"])
    return {
        "model": "SIR",
        "method": method,
        "parameters": {"beta": beta, "gamma": gamma},
        "std_errors": {"beta": float(fit["std_errors"][0]), "gamma": float(fit["std_errors"][1])},
        "R0": _ratio(beta, gamma),
        "rmse_I": rmse_I, "mae_I": mae_I,
        "rmse_R": rmse_R, "mae_R": mae_R,
        "cost": fit["cost"], "success": fit["success"],
        "fitted_I": out["I"], "fitted_R": out["R"],
    }


def fit_seir(I_obs, R_obs, N, E_obs=None, method="least_squares"):
    """Fit beta_eff (= beta * r with r = 1), sigma and gamma of the SEIR model.

    ``E_obs`` is optional; when given it contributes to the residuals.
    """
    I_obs = _as_series(I_obs)
    R_obs = _as_series(R_obs)
    use_E = E_obs is not None
    E_arr = _as_series(E_obs) if use_E else None
    n_days = I_obs.size - 1
    E0 = float(E_arr[0]) if use_E else 0.0
    I0, R0 = float(I_obs[0]), float(R_obs[0])
    scale_I, scale_R = _scale(I_obs), _scale(R_obs)
    scale_E = _scale(E_arr) if use_E else 1.0

    def simulate(p):
        model = SEIRModel({"N": N, "beta": float(p[0]), "sigma": float(p[1]),
                           "gamma": float(p[2]), "r": 1.0,
                           "S0": N - E0 - I0 - R0, "E0": E0, "I0": I0, "R0": R0,
                           "days": n_days, "dt": 1.0})
        return model.run_simulation()

    n_parts = 3 if use_E else 2

    def residuals(p):
        try:
            out = simulate(p)
        except ValueError:
            return np.full(n_parts * I_obs.size, PENALTY)
        parts = [(out["I"] - I_obs) / scale_I, (out["R"] - R_obs) / scale_R]
        if use_E:
            parts.append((out["E"] - E_arr) / scale_E)
        return np.concatenate(parts)

    fit = _fit(residuals, SEIR_STARTS, SEIR_BOUNDS, method)
    beta, sigma, gamma = (float(v) for v in fit["params"])
    out = simulate(fit["params"])
    rmse_I, mae_I = _metrics(I_obs, out["I"])
    rmse_R, mae_R = _metrics(R_obs, out["R"])
    return {
        "model": "SEIR",
        "method": method,
        "parameters": {"beta_eff": beta, "sigma": sigma, "gamma": gamma},
        "std_errors": {"beta_eff": float(fit["std_errors"][0]),
                       "sigma": float(fit["std_errors"][1]),
                       "gamma": float(fit["std_errors"][2])},
        "R0": _ratio(beta, gamma),
        "rmse_I": rmse_I, "mae_I": mae_I,
        "rmse_R": rmse_R, "mae_R": mae_R,
        "cost": fit["cost"], "success": fit["success"],
        "fitted_I": out["I"], "fitted_R": out["R"],
    }


def run_parameter_estimation(daily, N, method="least_squares"):
    """Fit SI, SIR and SEIR models to a daily compartment table.

    ``daily`` must contain columns I, R and E (as produced by
    ``DataProcessor.compute_compartments``).  Returns a dict of fit results.
    """
    I_obs = daily["I"].to_numpy(dtype=float)
    R_obs = daily["R"].to_numpy(dtype=float)
    E_obs = daily["E"].to_numpy(dtype=float)
    return {
        "SI": fit_si(I_obs, N, method=method),
        "SIR": fit_sir(I_obs, R_obs, N, method=method),
        "SEIR": fit_seir(I_obs, R_obs, N, E_obs=E_obs, method=method),
    }


def write_estimation_report(fits, path):
    """Write fitted parameters, standard errors and errors to a text file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Parameter estimation results", "=" * 40, ""]
    for name, fit in fits.items():
        lines.append(f"Model: {fit['model']}  (method: {fit['method']}, converged: {fit['success']})")
        for key, value in fit["parameters"].items():
            se = fit["std_errors"].get(key, float("nan"))
            lines.append(f"  {key} = {value:.6g} +/- {se:.3g}")
        r0 = fit.get("R0")
        lines.append(f"  R0 = {r0:.4f}" if r0 is not None else "  R0 = not applicable")
        lines.append(f"  RMSE(I) = {fit['rmse_I']:.4f}   MAE(I) = {fit['mae_I']:.4f}")
        if fit.get("rmse_R") is not None:
            lines.append(f"  RMSE(R) = {fit['rmse_R']:.4f}   MAE(R) = {fit['mae_R']:.4f}")
        lines.append(f"  Least-squares cost = {fit['cost']:.6g}")
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path
