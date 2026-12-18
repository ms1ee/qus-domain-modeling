"""Parameter estimation for SI, SIR and SEIR models fitted to processed Hubei data.

Algorithms: multi-start L-BFGS-B minimisation of the sum of squared (normalised)
residuals, followed by a bounded trust-region least-squares refinement that also
provides the Jacobian used for standard errors.
"""

from __future__ import annotations

import itertools

import numpy as np
from scipy.optimize import least_squares, minimize

from common_utils import get_logger, save_text
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel

logger = get_logger()
MIN_RATE = 1e-4
MAX_RATE = 10.0


def _scale(values) -> float:
    return max(float(np.max(np.abs(values))), 1.0)


def _grid(*value_lists) -> list:
    return [np.array(combo, dtype=float) for combo in itertools.product(*value_lists)]


def _multistart_fit(residual, starts, lower, upper) -> dict:
    """Fit parameters with multi-start L-BFGS-B followed by least-squares refinement."""
    lower = np.asarray(lower, dtype=float)
    upper = np.asarray(upper, dtype=float)
    bounds = list(zip(lower, upper))

    def objective(p):
        r = residual(p)
        return float(np.dot(r, r))

    best_x, best_f = None, np.inf
    for x0 in starts:
        result = minimize(objective, np.clip(x0, lower, upper), method="L-BFGS-B", bounds=bounds)
        if np.isfinite(result.fun) and result.fun < best_f:
            best_x, best_f = result.x, float(result.fun)
    if best_x is None:
        raise RuntimeError("parameter estimation failed: no starting point converged")

    refined = least_squares(
        residual, best_x, bounds=(lower, upper), method="trf", x_scale="jac", max_nfev=500
    )
    params = refined.x
    resid = residual(params)
    n_obs, n_par = resid.size, params.size
    sse = float(np.dot(resid, resid))
    sigma2 = sse / max(n_obs - n_par, 1)
    try:
        cov = np.linalg.pinv(refined.jac.T @ refined.jac) * sigma2
        std = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        std = np.full(n_par, np.nan)
    return {
        "params": params,
        "std_errors": std,
        "sse": sse,
        "rmse": float(np.sqrt(sse / n_obs)),
        "n_obs": int(n_obs),
        "converged": bool(refined.success),
    }


def _package(name, names, fit, predicted, r0=None) -> dict:
    return {
        "name": name,
        "parameters": {n: float(v) for n, v in zip(names, fit["params"])},
        "std_errors": {n: float(v) for n, v in zip(names, fit["std_errors"])},
        "rmse": fit["rmse"],
        "sse": fit["sse"],
        "n_obs": fit["n_obs"],
        "converged": fit["converged"],
        "R0": r0,
        "predicted": predicted,
    }


def fit_si(i_obs, population: float) -> dict:
    """Fit the effective transmission rate beta*r of the SI model to active cases."""
    i_obs = np.asarray(i_obs, dtype=float)
    days = len(i_obs) - 1
    if days < 2:
        raise ValueError("at least three observations are required for estimation")
    i0 = max(float(i_obs[0]), 1.0)
    scale = _scale(i_obs)

    def run(p):
        return SIModel(
            {"N": population, "beta": float(p[0]), "r": 1.0, "S0": population - i0,
             "I0": i0, "days": days, "dt": 1.0}
        ).run_simulation()

    def residual(p):
        return (run(p)["I"] - i_obs) / scale

    fit = _multistart_fit(residual, _grid([0.01, 0.1, 0.5, 1.0]), [0.0], [MAX_RATE])
    predicted = {"I": run(fit["params"])["I"]}
    return _package("SI", ["beta_eff"], fit, predicted)


def fit_sir(i_obs, r_obs, population: float) -> dict:
    """Fit beta and gamma of the SIR model to active infections and removed cases."""
    i_obs = np.asarray(i_obs, dtype=float)
    r_obs = np.asarray(r_obs, dtype=float)
    days = len(i_obs) - 1
    if days < 2:
        raise ValueError("at least three observations are required for estimation")
    i0 = max(float(i_obs[0]), 1.0)
    r_init = max(float(r_obs[0]), 0.0)
    s0 = population - i0 - r_init
    if s0 < 0:
        raise ValueError("abnormal initial conditions: I0 + R0 exceed the population")
    scale_i, scale_r = _scale(i_obs), _scale(r_obs)

    def run(p):
        return SIRModel(
            {"N": population, "beta": float(p[0]), "gamma": float(p[1]), "S0": s0,
             "I0": i0, "R0": r_init, "days": days, "dt": 1.0}
        ).run_simulation()

    def residual(p):
        pred = run(p)
        return np.concatenate([(pred["I"] - i_obs) / scale_i, (pred["R"] - r_obs) / scale_r])

    starts = _grid([0.01, 0.05, 0.2], [0.05, 0.1, 0.3])
    fit = _multistart_fit(residual, starts, [0.0, MIN_RATE], [MAX_RATE, MAX_RATE])
    final = run(fit["params"])
    beta, gamma = float(fit["params"][0]), float(fit["params"][1])
    predicted = {"I": final["I"], "R": final["R"]}
    return _package("SIR", ["beta", "gamma"], fit, predicted, r0=beta / gamma)


def fit_seir(e_obs, i_obs, r_obs, population: float) -> dict:
    """Fit beta_eff (= beta*r with r=1), sigma and gamma of the SEIR model."""
    e_obs = np.asarray(e_obs, dtype=float)
    i_obs = np.asarray(i_obs, dtype=float)
    r_obs = np.asarray(r_obs, dtype=float)
    days = len(i_obs) - 1
    if days < 2:
        raise ValueError("at least three observations are required for estimation")
    e0 = max(float(e_obs[0]), 0.0)
    i0 = max(float(i_obs[0]), 1.0)
    r_init = max(float(r_obs[0]), 0.0)
    s0 = population - e0 - i0 - r_init
    if s0 < 0:
        raise ValueError("abnormal initial conditions: E0 + I0 + R0 exceed the population")
    scale_e, scale_i, scale_r = _scale(e_obs), _scale(i_obs), _scale(r_obs)

    def run(p):
        return SEIRModel(
            {"N": population, "beta": float(p[0]), "r": 1.0, "sigma": float(p[1]),
             "gamma": float(p[2]), "S0": s0, "E0": e0, "I0": i0, "R0": r_init,
             "days": days, "dt": 1.0}
        ).run_simulation()

    def residual(p):
        pred = run(p)
        return np.concatenate([
            (pred["E"] - e_obs) / scale_e,
            (pred["I"] - i_obs) / scale_i,
            (pred["R"] - r_obs) / scale_r,
        ])

    starts = _grid([0.1, 0.5, 1.0], [0.1, 0.2, 0.5], [0.05, 0.1, 0.2])
    fit = _multistart_fit(residual, starts, [0.0, MIN_RATE, MIN_RATE], [MAX_RATE] * 3)
    final = run(fit["params"])
    beta_eff, sigma, gamma = (float(v) for v in fit["params"])
    predicted = {"E": final["E"], "I": final["I"], "R": final["R"]}
    return _package(
        "SEIR", ["beta_eff", "sigma", "gamma"], fit, predicted, r0=beta_eff / gamma
    )


def fit_all(series, population: float) -> dict:
    """Fit SI, SIR and SEIR to the processed series (columns S, E, I, R)."""
    e_obs = series["E"].to_numpy(float)
    i_obs = series["I"].to_numpy(float)
    r_obs = series["R"].to_numpy(float)
    fits = {}
    for name, func in (
        ("SI", lambda: fit_si(i_obs, population)),
        ("SIR", lambda: fit_sir(i_obs, r_obs, population)),
        ("SEIR", lambda: fit_seir(e_obs, i_obs, r_obs, population)),
    ):
        try:
            fits[name] = func()
            logger.info("%s fitted: %s", name, fits[name]["parameters"])
        except Exception as exc:  # noqa: BLE001 - one failing model must not stop the others
            logger.error("parameter estimation for %s failed: %s", name, exc)
    return fits


def write_estimation_report(path: str, fits: dict, data_info: dict) -> str:
    """Write fitted values, standard errors, relative errors and fit statistics."""
    lines = ["Parameter estimation results", "=" * 60]
    for key, value in data_info.items():
        lines.append(f"{key}: {value}")
    for name in ("SI", "SIR", "SEIR"):
        fit = fits.get(name)
        lines.append("")
        if fit is None:
            lines.append(f"Model {name}: estimation not available")
            continue
        lines.append(f"Model {name}")
        for param, value in fit["parameters"].items():
            se = fit["std_errors"][param]
            rel = se / abs(value) if value != 0 else float("nan")
            lines.append(f"  {param} = {value:.6g} +/- {se:.3g} (relative error {rel:.2%})")
        lines.append(f"  RMSE = {fit['rmse']:.4f}; observations = {fit['n_obs']}; "
                     f"converged = {fit['converged']}")
        if fit["R0"] is not None:
            lines.append(f"  R0 (beta/gamma) = {fit['R0']:.4f}")
    text = "\n".join(lines) + "\n"
    save_text(path, text, backup=True)
    return text
