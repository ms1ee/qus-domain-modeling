"""Parameter estimation for the SI, SIR and SEIR models.

Models are fitted to daily active infectious cases (I) and removed cases (R)
with multi-start non-linear least squares (scipy.optimize.least_squares). Standard
errors come from the Gauss-Newton covariance matrix at the optimum.
"""

import logging

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares

from data_management import write_text

logger = logging.getLogger(__name__)


def _rhs_si(y, t, N, beta):
    S, I = y
    new = beta * S * I / N
    return [-new, new]


def _rhs_sir(y, t, N, beta, gamma):
    S, I, R = y
    new = beta * S * I / N
    return [-new, new - gamma * I, gamma * I]


def _rhs_seir(y, t, N, beta, sigma, gamma):
    S, E, I, R = y
    new = beta * S * I / N
    return [-new, new - sigma * E, sigma * E - gamma * I, gamma * I]


def _scale(*arrays):
    """Residual scale: the largest observed magnitude (at least 1)."""
    return max(1.0, max(float(np.max(np.abs(a))) for a in arrays))


def _summarize(model_name, names, result, extras):
    """Convert a least_squares result into a parameter report dictionary."""
    n_residuals = result.fun.size
    dof = max(n_residuals - len(names), 1)
    s2 = 2.0 * result.cost / dof
    jtj = result.jac.T @ result.jac
    cov = np.linalg.pinv(jtj) * s2
    std_errors = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    parameters = {}
    for name, value, error in zip(names, result.x, std_errors):
        rel = abs(error / value) * 100.0 if value != 0 else float("nan")
        parameters[name] = {
            "value": float(value),
            "std_error": float(error),
            "relative_error_pct": float(rel),
        }
    report = {
        "model": model_name,
        "parameters": parameters,
        "cost": float(result.cost),
        "success": bool(result.success),
        "message": str(result.message),
        "n_observations": int(n_residuals),
    }
    report.update(extras)
    return report


def _multistart_fit(model_name, residual_fn, starts, lower, upper, names, extras):
    """Run least squares from several starting points and keep the best fit."""
    best = None
    for x0 in starts:
        try:
            result = least_squares(residual_fn, np.asarray(x0, dtype=float),
                                   bounds=(lower, upper), method="trf")
        except (ValueError, RuntimeError, FloatingPointError) as exc:
            logger.warning("%s fit from start %s failed: %s", model_name, x0, exc)
            continue
        if best is None or result.cost < best.cost:
            best = result
    if best is None:
        raise RuntimeError(f"{model_name} parameter estimation failed for all starting points")
    logger.info("%s estimate: %s", model_name,
                ", ".join(f"{n}={v:.5g}" for n, v in zip(names, best.x)))
    return _summarize(model_name, names, best, extras)


def estimate_si(I_obs, N, S0, I0):
    """Fit beta of the SI model to observed infectious counts."""
    I_obs = np.asarray(I_obs, dtype=float)
    t = np.arange(I_obs.size, dtype=float)
    scale = _scale(I_obs)

    def residual(p):
        sol = odeint(_rhs_si, [S0, I0], t, args=(N, p[0]))
        return np.nan_to_num((sol[:, 1] - I_obs) / scale)

    return _multistart_fit(
        "SI", residual,
        starts=[[0.01], [0.05], [0.2], [0.5]],
        lower=np.array([1e-6]), upper=np.array([5.0]),
        names=["beta"],
        extras={"initial_conditions": {"N": N, "S0": S0, "I0": I0}})


def estimate_sir(I_obs, R_obs, N, S0, I0, R0):
    """Fit beta and gamma of the SIR model to observed I and R series."""
    I_obs = np.asarray(I_obs, dtype=float)
    R_obs = np.asarray(R_obs, dtype=float)
    t = np.arange(I_obs.size, dtype=float)
    scale = _scale(I_obs, R_obs)

    def residual(p):
        sol = odeint(_rhs_sir, [S0, I0, R0], t, args=(N, p[0], p[1]))
        return np.nan_to_num(np.concatenate([(sol[:, 1] - I_obs) / scale,
                                             (sol[:, 2] - R_obs) / scale]))

    estimate = _multistart_fit(
        "SIR", residual,
        starts=[(0.1, 0.05), (0.3, 0.1), (0.5, 0.2), (0.2, 0.3)],
        lower=np.array([1e-6, 1e-4]), upper=np.array([5.0, 5.0]),
        names=["beta", "gamma"],
        extras={"initial_conditions": {"N": N, "S0": S0, "I0": I0, "R0": R0}})
    beta = estimate["parameters"]["beta"]["value"]
    gamma = estimate["parameters"]["gamma"]["value"]
    estimate["basic_reproduction_number"] = beta / gamma if gamma > 0 else float("inf")
    return estimate


def estimate_seir(I_obs, R_obs, N, S0, E0, I0, R0):
    """Fit beta, sigma and gamma of the SEIR model to observed I and R series."""
    I_obs = np.asarray(I_obs, dtype=float)
    R_obs = np.asarray(R_obs, dtype=float)
    t = np.arange(I_obs.size, dtype=float)
    scale = _scale(I_obs, R_obs)

    def residual(p):
        sol = odeint(_rhs_seir, [S0, E0, I0, R0], t, args=(N, p[0], p[1], p[2]))
        return np.nan_to_num(np.concatenate([(sol[:, 2] - I_obs) / scale,
                                             (sol[:, 3] - R_obs) / scale]))

    estimate = _multistart_fit(
        "SEIR", residual,
        starts=[(0.3, 0.2, 0.1), (0.5, 0.1, 0.2), (0.2, 0.3, 0.05)],
        lower=np.array([1e-6, 1e-3, 1e-4]), upper=np.array([5.0, 5.0, 5.0]),
        names=["beta", "sigma", "gamma"],
        extras={"initial_conditions": {"N": N, "S0": S0, "E0": E0, "I0": I0, "R0": R0}})
    beta = estimate["parameters"]["beta"]["value"]
    gamma = estimate["parameters"]["gamma"]["value"]
    estimate["basic_reproduction_number"] = beta / gamma if gamma > 0 else float("inf")
    return estimate


def format_parameter_estimation(estimates):
    """Build the text report for all fitted models."""
    lines = ["Parameter estimation results", "=" * 60, ""]
    for name, est in estimates.items():
        lines.append(f"Model: {name}")
        lines.append(f"  Fit converged: {est['success']} ({est['message']})")
        lines.append(f"  Number of observations (residuals): {est['n_observations']}")
        lines.append(f"  Residual cost: {est['cost']:.6g}")
        for pname, info in est["parameters"].items():
            lines.append(
                f"  {pname} = {info['value']:.6g} +/- {info['std_error']:.3g} "
                f"(relative error {info['relative_error_pct']:.2f}%)")
        if "basic_reproduction_number" in est:
            lines.append(f"  Basic reproduction number R0 = {est['basic_reproduction_number']:.4g}")
        lines.append("")
    return "\n".join(lines)


def write_parameter_estimation(path, estimates):
    """Write the parameter estimation report file."""
    return write_text(path, format_parameter_estimation(estimates))
