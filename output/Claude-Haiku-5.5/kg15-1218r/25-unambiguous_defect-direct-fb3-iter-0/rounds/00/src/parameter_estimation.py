"""Least-squares parameter estimation for the SI, SIR and SEIR models."""

import logging
import warnings

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares

from utils import write_text

logger = logging.getLogger(__name__)


def _si_rhs(y, _t, beta, population):
    susceptible, infected = y
    new = beta * susceptible * infected / population
    return [-new, new]


def _sir_rhs(y, _t, beta, gamma, population):
    susceptible, infected, _ = y
    new = beta * susceptible * infected / population
    return [-new, new - gamma * infected, gamma * infected]


def _seir_rhs(y, _t, beta, sigma, gamma, population):
    susceptible, exposed, infected, _ = y
    new = beta * susceptible * infected / population
    return [-new, new - sigma * exposed, sigma * exposed - gamma * infected, gamma * infected]


def _simulate(rhs, y0, t, args):
    """Integrate an ODE with odeint, silencing numerical warnings."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with np.errstate(all="ignore"):
            return odeint(rhs, y0, t, args=args)


def _clean(residual):
    return np.nan_to_num(residual, nan=1e3, posinf=1e3, neginf=-1e3)


def _scale(observed):
    return max(float(np.max(np.abs(observed))), 1.0)


def _rmse(predicted, observed):
    return float(np.sqrt(np.mean((np.asarray(predicted) - np.asarray(observed)) ** 2)))


def _standard_errors(result):
    """Approximate standard errors from the Jacobian at the optimum."""
    jac = result.jac
    m, n = jac.shape
    dof = max(m - n, 1)
    residual_variance = 2.0 * result.cost / dof
    try:
        covariance = np.linalg.pinv(jac.T @ jac) * residual_variance
        return np.sqrt(np.clip(np.diag(covariance), 0.0, None))
    except np.linalg.LinAlgError:
        return np.full(n, np.nan)


def _least_squares(residual, x0, lower, upper, names):
    """Run a bounded least-squares fit and collect values and standard errors."""
    result = least_squares(
        residual, np.asarray(x0, dtype=float), bounds=(lower, upper),
        method="trf", max_nfev=500,
    )
    standard_errors = _standard_errors(result)
    estimate = {
        "parameter_names": list(names),
        "success": bool(result.success),
        "message": str(result.message),
        "cost": float(result.cost),
    }
    for index, name in enumerate(names):
        estimate[name] = float(result.x[index])
        estimate[f"{name}_se"] = float(standard_errors[index])
    return estimate


def fit_si(time, I_obs, population):
    """Fit the effective SI coefficient beta (= beta * r) to infectious counts."""
    t = np.asarray(time, dtype=float)
    I_obs = np.asarray(I_obs, dtype=float)
    N = float(population)
    I0 = max(float(I_obs[0]), 1.0)
    S0 = N - I0
    scale = _scale(I_obs)

    def simulate(params):
        return _simulate(_si_rhs, [S0, I0], t, (params[0], N))

    def residual(params):
        return _clean((simulate(params)[:, 1] - I_obs) / scale)

    estimate = _least_squares(residual, [0.2], [1e-6], [10.0], ["beta"])
    estimate["rmse_I"] = _rmse(simulate([estimate["beta"]])[:, 1], I_obs)
    return estimate


def fit_sir(time, I_obs, R_obs, population):
    """Fit beta and gamma of the SIR model to active and removed case counts."""
    t = np.asarray(time, dtype=float)
    I_obs = np.asarray(I_obs, dtype=float)
    R_obs = np.asarray(R_obs, dtype=float)
    N = float(population)
    I0 = max(float(I_obs[0]), 1.0)
    R_init = max(float(R_obs[0]), 0.0)
    S0 = N - I0 - R_init
    scale_i, scale_r = _scale(I_obs), _scale(R_obs)

    def simulate(params):
        return _simulate(_sir_rhs, [S0, I0, R_init], t, (params[0], params[1], N))

    def residual(params):
        solution = simulate(params)
        return np.concatenate([
            _clean((solution[:, 1] - I_obs) / scale_i),
            _clean((solution[:, 2] - R_obs) / scale_r),
        ])

    estimate = _least_squares(residual, [0.2, 0.1], [1e-6, 1e-6], [5.0, 5.0],
                              ["beta", "gamma"])
    solution = simulate([estimate["beta"], estimate["gamma"]])
    estimate["R0"] = estimate["beta"] / estimate["gamma"]
    estimate["rmse_I"] = _rmse(solution[:, 1], I_obs)
    estimate["rmse_R"] = _rmse(solution[:, 2], R_obs)
    return estimate


def fit_seir(time, E_obs, I_obs, R_obs, population):
    """Fit beta, sigma and gamma of the SEIR model to E, I and R counts."""
    t = np.asarray(time, dtype=float)
    E_obs = np.asarray(E_obs, dtype=float)
    I_obs = np.asarray(I_obs, dtype=float)
    R_obs = np.asarray(R_obs, dtype=float)
    N = float(population)
    E_init = max(float(E_obs[0]), 0.0)
    I0 = max(float(I_obs[0]), 1.0)
    R_init = max(float(R_obs[0]), 0.0)
    S0 = N - E_init - I0 - R_init
    scale_e, scale_i, scale_r = _scale(E_obs), _scale(I_obs), _scale(R_obs)

    def simulate(params):
        return _simulate(_seir_rhs, [S0, E_init, I0, R_init], t,
                         (params[0], params[1], params[2], N))

    def residual(params):
        solution = simulate(params)
        return np.concatenate([
            _clean((solution[:, 1] - E_obs) / scale_e),
            _clean((solution[:, 2] - I_obs) / scale_i),
            _clean((solution[:, 3] - R_obs) / scale_r),
        ])

    estimate = _least_squares(
        residual, [0.3, 0.2, 0.1], [1e-6, 1e-6, 1e-6], [5.0, 5.0, 5.0],
        ["beta", "sigma", "gamma"])
    solution = simulate([estimate["beta"], estimate["sigma"], estimate["gamma"]])
    estimate["R0"] = estimate["beta"] / estimate["gamma"]
    estimate["rmse_E"] = _rmse(solution[:, 1], E_obs)
    estimate["rmse_I"] = _rmse(solution[:, 2], I_obs)
    estimate["rmse_R"] = _rmse(solution[:, 3], R_obs)
    return estimate


def estimate_all(compartments, population):
    """Fit SI, SIR and SEIR models to the daily compartment series.

    A failing fit is recorded as {"error": message} instead of stopping the run.
    """
    t = np.arange(len(compartments), dtype=float)
    E_obs = compartments["E"].to_numpy(dtype=float)
    I_obs = compartments["I"].to_numpy(dtype=float)
    R_obs = compartments["R"].to_numpy(dtype=float)
    fitters = {
        "SI": lambda: fit_si(t, I_obs, population),
        "SIR": lambda: fit_sir(t, I_obs, R_obs, population),
        "SEIR": lambda: fit_seir(t, E_obs, I_obs, R_obs, population),
    }
    results = {}
    for name, fitter in fitters.items():
        try:
            results[name] = fitter()
            logger.info("%s fit finished: %s", name, {
                k: v for k, v in results[name].items() if k in results[name]["parameter_names"]})
        except Exception as exc:  # keep the other fits running
            logger.exception("%s parameter estimation failed", name)
            results[name] = {"error": str(exc)}
    return results


def write_estimation_report(estimates, path, backup_dir=None):
    """Write fitted values, standard errors and fit diagnostics to a text file."""
    lines = [
        "Parameter estimation results (least-squares fit to Hubei COVID-19 data)",
        "=" * 72,
        "Standard errors are approximations from the Jacobian at the optimum.",
    ]
    for model_name in ("SI", "SIR", "SEIR"):
        estimate = estimates.get(model_name, {})
        lines.append("")
        lines.append(f"Model: {model_name}")
        if "error" in estimate:
            lines.append(f"  status: failed ({estimate['error']})")
            continue
        for name in estimate["parameter_names"]:
            label = "beta*r (effective)" if model_name == "SI" and name == "beta" else name
            lines.append(
                f"  {label} = {estimate[name]:.6g} +/- {estimate[name + '_se']:.4g}")
        if "R0" in estimate:
            lines.append(f"  R0 = beta/gamma = {estimate['R0']:.4f}")
        for key in sorted(k for k in estimate if k.startswith("rmse_")):
            lines.append(f"  {key} = {estimate[key]:.2f}")
        lines.append(f"  converged = {estimate['success']} ({estimate['message']})")
    text = "\n".join(lines) + "\n"
    write_text(path, text, backup_dir)
    return path
