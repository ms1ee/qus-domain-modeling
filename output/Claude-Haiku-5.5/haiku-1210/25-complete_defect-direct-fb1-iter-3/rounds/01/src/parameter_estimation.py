"""Parameter estimation for the SIR and SEIR models fitted to observed data.

Least-squares fits (multi-start trust-region reflective) are used for the
primary estimate; a Nelder-Mead search from the best point provides an
independent cross-check. Standard errors come from the Gauss-Newton covariance.
"""

import logging
import os

import numpy as np
from scipy.optimize import least_squares, minimize

from models.seir_model import SEIRModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

PENALTY = 1e6
LOWER_BOUND = 1e-6
UPPER_BOUND = 5.0


def predict_sir(beta, gamma, population, I0, R0, days):
    """Simulate the SIR model with daily output."""
    model = SIRModel({
        "N": population, "beta": beta, "gamma": gamma,
        "S0": population - I0 - R0, "I0": I0, "R0": R0,
        "days": days, "dt": 1.0,
    })
    return model.run_simulation()


def predict_seir(beta, sigma, gamma, population, I0, R0, days):
    """Simulate the SEIR model with daily output (E0 = 0)."""
    model = SEIRModel({
        "N": population, "beta": beta, "sigma": sigma, "gamma": gamma,
        "S0": population - I0 - R0, "E0": 0.0, "I0": I0, "R0": R0,
        "days": days, "dt": 1.0,
    })
    return model.run_simulation()


def _prepare_observations(I_obs, R_obs, population):
    """Validate observed series and derive initial conditions and scale."""
    I_arr = np.asarray(I_obs, dtype=float).ravel()
    R_arr = np.asarray(R_obs, dtype=float).ravel()
    if I_arr.size != R_arr.size:
        raise ValueError("I and R series must have equal length")
    if I_arr.size < 3:
        raise ValueError("at least 3 observations are required")
    if not (np.all(np.isfinite(I_arr)) and np.all(np.isfinite(R_arr))):
        raise ValueError("observations contain non-finite values")
    population = float(population)
    if population <= 0:
        raise ValueError("population must be positive")
    I0 = max(float(I_arr[0]), 1.0)
    R0 = max(float(R_arr[0]), 0.0)
    if I0 + R0 >= population:
        raise ValueError("initial infected plus recovered exceed the population")
    scale = max(float(np.max(np.abs(I_arr))), float(np.max(np.abs(R_arr))), 1.0)
    return I_arr, R_arr, population, I0, R0, I_arr.size - 1, scale


def _residual_vector(predicted, I_obs, R_obs, scale):
    """Stack scaled residuals of the infected and removed series."""
    return np.concatenate([(predicted["I"] - I_obs) / scale,
                           (predicted["R"] - R_obs) / scale])


def _sir_residuals(params, population, I_obs, R_obs, I0, R0, days, scale):
    beta, gamma = float(params[0]), float(params[1])
    try:
        predicted = predict_sir(beta, gamma, population, I0, R0, days)
    except ValueError:
        return np.full(2 * I_obs.size, PENALTY)
    return _residual_vector(predicted, I_obs, R_obs, scale)


def _seir_residuals(params, population, I_obs, R_obs, I0, R0, days, scale):
    beta, sigma, gamma = float(params[0]), float(params[1]), float(params[2])
    try:
        predicted = predict_seir(beta, sigma, gamma, population, I0, R0, days)
    except ValueError:
        return np.full(2 * I_obs.size, PENALTY)
    return _residual_vector(predicted, I_obs, R_obs, scale)


def _multistart_least_squares(residual_fn, starts, lower, upper):
    """Run bounded least squares from several starting points; return the best."""
    best = None
    for x0 in starts:
        try:
            result = least_squares(residual_fn, np.asarray(x0, dtype=float),
                                   bounds=(lower, upper), method="trf",
                                   x_scale="jac", max_nfev=300)
        except (ValueError, RuntimeError) as exc:
            logger.warning("least-squares start %s failed: %s", x0, exc)
            continue
        if best is None or result.cost < best.cost:
            best = result
    if best is None:
        raise RuntimeError("parameter estimation failed for all starting points")
    return best


def _nelder_mead(residual_fn, x0, lower, upper):
    """Derivative-free cross-check minimising the sum of squared residuals."""
    def objective(params):
        return float(np.sum(residual_fn(params) ** 2))

    bounds = list(zip(lower, upper))
    result = minimize(objective, x0, method="Nelder-Mead", bounds=bounds,
                      options={"xatol": 1e-8, "fatol": 1e-12, "maxiter": 2000})
    return result.x, float(result.fun)


def _standard_errors(result):
    """Standard errors from the Gauss-Newton covariance estimate."""
    jac = np.asarray(result.jac, dtype=float)
    dof = max(result.fun.size - result.x.size, 1)
    residual_variance = 2.0 * result.cost / dof
    cov = residual_variance * np.linalg.pinv(jac.T @ jac)
    return np.sqrt(np.clip(np.diag(cov), 0.0, None))


def _fit_metrics(predicted, I_obs, R_obs):
    """Root-mean-square errors in raw units for the I and R series."""
    rmse_I = float(np.sqrt(np.mean((predicted["I"] - I_obs) ** 2)))
    rmse_R = float(np.sqrt(np.mean((predicted["R"] - R_obs) ** 2)))
    return rmse_I, rmse_R


def estimate_sir(I_obs, R_obs, population):
    """Estimate beta and gamma of the SIR model from observed I and R series."""
    I_arr, R_arr, population, I0, R0, days, scale = _prepare_observations(
        I_obs, R_obs, population)

    def residual_fn(params):
        return _sir_residuals(params, population, I_arr, R_arr, I0, R0, days, scale)

    lower = np.array([LOWER_BOUND, LOWER_BOUND])
    upper = np.array([UPPER_BOUND, UPPER_BOUND])
    starts = [np.array([0.1, 0.05]), np.array([0.3, 0.1]), np.array([1.0, 0.5])]
    best = _multistart_least_squares(residual_fn, starts, lower, upper)
    nm_x, nm_sse = _nelder_mead(residual_fn, best.x, lower, upper)
    errors = _standard_errors(best)

    beta, gamma = float(best.x[0]), float(best.x[1])
    predicted = predict_sir(beta, gamma, population, I0, R0, days)
    rmse_I, rmse_R = _fit_metrics(predicted, I_arr, R_arr)
    return {
        "model": "SIR",
        "parameters": {"beta": beta, "gamma": gamma},
        "standard_errors": {"beta": float(errors[0]), "gamma": float(errors[1])},
        "R0": beta / gamma if gamma > 0 else float("nan"),
        "scaled_sse": float(2.0 * best.cost),
        "rmse_I": rmse_I,
        "rmse_R": rmse_R,
        "nelder_mead_parameters": {"beta": float(nm_x[0]), "gamma": float(nm_x[1])},
        "nelder_mead_scaled_sse": nm_sse,
        "converged": bool(best.success),
        "observations": int(I_arr.size),
        "initial": {"N": population, "I0": I0, "R0": R0, "E0": 0.0},
        "predicted": predicted,
    }


def estimate_seir(I_obs, R_obs, population):
    """Estimate beta, sigma and gamma of the SEIR model from observed I and R series."""
    I_arr, R_arr, population, I0, R0, days, scale = _prepare_observations(
        I_obs, R_obs, population)

    def residual_fn(params):
        return _seir_residuals(params, population, I_arr, R_arr, I0, R0, days, scale)

    lower = np.array([LOWER_BOUND] * 3)
    upper = np.array([UPPER_BOUND] * 3)
    starts = [np.array([0.3, 0.2, 0.1]), np.array([0.5, 0.3, 0.2]), np.array([0.8, 0.1, 0.05])]
    best = _multistart_least_squares(residual_fn, starts, lower, upper)
    nm_x, nm_sse = _nelder_mead(residual_fn, best.x, lower, upper)
    errors = _standard_errors(best)

    beta, sigma, gamma = (float(v) for v in best.x)
    predicted = predict_seir(beta, sigma, gamma, population, I0, R0, days)
    rmse_I, rmse_R = _fit_metrics(predicted, I_arr, R_arr)
    return {
        "model": "SEIR",
        "parameters": {"beta": beta, "sigma": sigma, "gamma": gamma},
        "standard_errors": {"beta": float(errors[0]), "sigma": float(errors[1]),
                            "gamma": float(errors[2])},
        "R0": beta / gamma if gamma > 0 else float("nan"),
        "scaled_sse": float(2.0 * best.cost),
        "rmse_I": rmse_I,
        "rmse_R": rmse_R,
        "nelder_mead_parameters": {"beta": float(nm_x[0]), "sigma": float(nm_x[1]),
                                   "gamma": float(nm_x[2])},
        "nelder_mead_scaled_sse": nm_sse,
        "converged": bool(best.success),
        "observations": int(I_arr.size),
        "initial": {"N": population, "I0": I0, "R0": R0, "E0": 0.0},
        "predicted": predicted,
    }


def write_parameter_estimation(path, sir_fit, seir_fit):
    """Write fitted parameters, standard errors and fit statistics to a text file."""
    lines = ["Parameter estimation results", "=" * 60, ""]
    for fit in (sir_fit, seir_fit):
        if fit is None:
            lines += ["Estimation not available.", ""]
            continue
        lines.append(f"Model: {fit['model']}")
        lines.append(f"Observations: {fit['observations']}")
        lines.append(f"Converged: {fit['converged']}")
        for name, value in fit["parameters"].items():
            se = fit["standard_errors"][name]
            lines.append(f"  {name} = {value:.6f} +/- {se:.6f}")
        lines.append(f"  R0 (beta/gamma) = {fit['R0']:.6f}")
        lines.append(f"  scaled SSE = {fit['scaled_sse']:.6f}")
        lines.append(f"  RMSE infected (I) = {fit['rmse_I']:.2f}")
        lines.append(f"  RMSE removed (R) = {fit['rmse_R']:.2f}")
        nm = ", ".join(f"{k}={v:.6f}" for k, v in fit["nelder_mead_parameters"].items())
        lines.append(f"  Nelder-Mead cross-check: {nm} (scaled SSE {fit['nelder_mead_scaled_sse']:.6f})")
        lines.append("")
    try:
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    except OSError as exc:
        raise OSError(f"cannot write {path}: {exc}") from exc
    return path
