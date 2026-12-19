"""Parameter estimation for the SIR and SEIR models.

Parameters are fitted by nonlinear least squares (scipy.optimize) to the
observed active infectious cases I and removed cases R, using several
starting points to reduce the risk of poor local minima. Standard errors
are obtained from the Gauss-Newton approximation of the covariance matrix.
"""

import logging

import numpy as np
from scipy.optimize import least_squares

from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from validation import check_positive

LOGGER = logging.getLogger("epidemic")

PARAM_LOW = 1e-6
PARAM_HIGH = 5.0
SIR_STARTS = [(0.05, 0.1), (0.2, 0.1), (0.3, 0.05), (0.5, 0.2)]
SEIR_STARTS = [(0.1, 0.1, 0.1), (0.3, 0.2, 0.1), (0.5, 0.3, 0.2),
               (0.2, 0.05, 0.05)]


def _prepare_observations(series, keys):
    """Return float arrays for ``keys`` after shape and finiteness checks."""
    arrays = {}
    for key in keys:
        if key not in series:
            raise ValueError(f"series is missing '{key}'")
        arr = np.asarray(series[key], dtype=float)
        if arr.ndim != 1 or arr.size < 2:
            raise ValueError(f"series '{key}' must be 1-D with >= 2 values")
        if not np.all(np.isfinite(arr)):
            raise ValueError(f"series '{key}' contains non-finite values")
        arrays[key] = arr
    lengths = {arr.size for arr in arrays.values()}
    if len(lengths) != 1:
        raise ValueError("observation series have different lengths")
    return arrays


def predict_sir(beta, gamma, population, i0, r0, days):
    """Simulate the SIR model with the given parameters (dt = 1 day)."""
    model = SIRModel({"N": population, "beta": beta, "gamma": gamma,
                      "I0": i0, "R0": r0, "days": days, "dt": 1.0})
    return model.run_simulation()


def predict_seir(beta, sigma, gamma, population, e0, i0, r0, days):
    """Simulate the SEIR model with the given parameters (dt = 1 day)."""
    model = SEIRModel({"N": population, "beta": beta, "sigma": sigma,
                       "gamma": gamma, "E0": e0, "I0": i0, "R0": r0,
                       "S0": population - e0 - i0 - r0, "days": days,
                       "dt": 1.0})
    return model.run_simulation()


def _multistart(residual_fn, starts, n_params):
    """Run least squares from several starting points, return the best."""
    lower = np.full(n_params, PARAM_LOW)
    upper = np.full(n_params, PARAM_HIGH)
    best = None
    for start in starts:
        try:
            result = least_squares(residual_fn, x0=np.asarray(start, float),
                                   bounds=(lower, upper), method="trf",
                                   max_nfev=500)
        except (ValueError, RuntimeError, FloatingPointError) as exc:
            LOGGER.warning("optimisation from %s failed: %s", start, exc)
            continue
        if best is None or result.cost < best.cost:
            best = result
    if best is None:
        raise RuntimeError("parameter estimation failed for all starts")
    return best


def _standard_errors(result):
    """Approximate standard errors from the Jacobian at the optimum."""
    jac = np.asarray(result.jac, dtype=float)
    n_resid, n_par = len(result.fun), len(result.x)
    dof = max(n_resid - n_par, 1)
    scale = 2.0 * result.cost / dof
    normal = jac.T @ jac
    try:
        cov = np.linalg.inv(normal)
    except np.linalg.LinAlgError:
        cov = np.linalg.pinv(normal)
    return np.sqrt(np.clip(np.diag(cov) * scale, 0.0, None))


def fit_sir(series, population):
    """Fit beta and gamma of the SIR model to I and R observations.

    Returns a dict with the estimates, standard errors, R0 = beta/gamma,
    RMSE values and convergence information.
    """
    check_positive("population", population)
    obs = _prepare_observations(series, ("I", "R"))
    i_obs, r_obs = obs["I"], obs["R"]
    n_days = i_obs.size - 1
    i0, r0 = float(i_obs[0]), float(r_obs[0])
    scale_i = max(float(np.max(np.abs(i_obs))), 1.0)
    scale_r = max(float(np.max(np.abs(r_obs))), 1.0)

    def residuals(params):
        beta, gamma = params
        pred = predict_sir(beta, gamma, population, i0, r0, n_days)
        return np.concatenate([(pred["I"] - i_obs) / scale_i,
                               (pred["R"] - r_obs) / scale_r])

    result = _multistart(residuals, SIR_STARTS, 2)
    errors = _standard_errors(result)
    beta, gamma = (float(v) for v in result.x)
    pred = predict_sir(beta, gamma, population, i0, r0, n_days)
    return {
        "model": "SIR",
        "beta": beta, "beta_se": float(errors[0]),
        "gamma": gamma, "gamma_se": float(errors[1]),
        "R0": beta / gamma,
        "rmse_I": float(np.sqrt(np.mean((pred["I"] - i_obs) ** 2))),
        "rmse_R": float(np.sqrt(np.mean((pred["R"] - r_obs) ** 2))),
        "cost": float(result.cost),
        "success": bool(result.success),
        "N": float(population), "I0": i0, "R0_initial": r0,
        "days": n_days,
    }


def fit_seir(series, population):
    """Fit beta, sigma and gamma of the SEIR model to I and R observations.

    The initial exposed count is taken from the estimated E series.
    """
    check_positive("population", population)
    obs = _prepare_observations(series, ("I", "R", "E"))
    i_obs, r_obs = obs["I"], obs["R"]
    n_days = i_obs.size - 1
    e0 = float(obs["E"][0])
    i0, r0 = float(i_obs[0]), float(r_obs[0])
    scale_i = max(float(np.max(np.abs(i_obs))), 1.0)
    scale_r = max(float(np.max(np.abs(r_obs))), 1.0)

    def residuals(params):
        beta, sigma, gamma = params
        pred = predict_seir(beta, sigma, gamma, population, e0, i0, r0,
                            n_days)
        return np.concatenate([(pred["I"] - i_obs) / scale_i,
                               (pred["R"] - r_obs) / scale_r])

    result = _multistart(residuals, SEIR_STARTS, 3)
    errors = _standard_errors(result)
    beta, sigma, gamma = (float(v) for v in result.x)
    pred = predict_seir(beta, sigma, gamma, population, e0, i0, r0, n_days)
    return {
        "model": "SEIR",
        "beta": beta, "beta_se": float(errors[0]),
        "sigma": sigma, "sigma_se": float(errors[1]),
        "gamma": gamma, "gamma_se": float(errors[2]),
        "R0": beta / gamma,
        "rmse_I": float(np.sqrt(np.mean((pred["I"] - i_obs) ** 2))),
        "rmse_R": float(np.sqrt(np.mean((pred["R"] - r_obs) ** 2))),
        "cost": float(result.cost),
        "success": bool(result.success),
        "N": float(population), "E0": e0, "I0": i0, "R0_initial": r0,
        "days": n_days,
    }


def write_estimation_report(path, sir_fit, seir_fit):
    """Write parameter_estimation.txt and return the lines written."""
    lines = ["Parameter estimation results (nonlinear least squares)",
             "Data: Hubei Province cumulative COVID-19 cases, daily values",
             ""]
    for fit in (sir_fit, seir_fit):
        lines.append(f"[{fit['model']}]")
        lines.append(f"  population N     : {fit['N']:.0f}")
        lines.append(f"  days fitted      : {fit['days']}")
        lines.append(f"  beta             : {fit['beta']:.6g} "
                     f"+/- {fit['beta_se']:.3g}")
        if fit["model"] == "SEIR":
            lines.append(f"  sigma            : {fit['sigma']:.6g} "
                         f"+/- {fit['sigma_se']:.3g}")
        lines.append(f"  gamma            : {fit['gamma']:.6g} "
                     f"+/- {fit['gamma_se']:.3g}")
        lines.append(f"  R0 (beta/gamma)  : {fit['R0']:.6g}")
        lines.append(f"  RMSE I           : {fit['rmse_I']:.4f}")
        lines.append(f"  RMSE R           : {fit['rmse_R']:.4f}")
        lines.append(f"  converged        : {fit['success']}")
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return lines
