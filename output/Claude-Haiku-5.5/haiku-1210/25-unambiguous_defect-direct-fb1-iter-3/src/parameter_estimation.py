"""Parameter estimation for the SI, SIR and SEIR models (PRD 2.2).

Parameters are fitted by non-linear least squares to the observed active
infections I(t) and removed counts R(t). Standard errors come from the
Jacobian at the solution: cov = (J^T J)^-1 * s^2.
"""

import logging

import numpy as np
from scipy.optimize import least_squares

from config import DEFAULT_CONFIG, HUBEI_POPULATION
from data_management import write_text_mirrored
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel

LOGGER = logging.getLogger(__name__)
PENALTY = 10.0
MAX_FUN_EVALS = 300


def _initial_state(observations):
    """Initial infectious and recovered counts taken from the first observation."""
    i0 = max(float(observations["I"][0]), 1.0)
    r0 = max(float(observations["R"][0]), 0.0)
    return i0, r0


def _fit(name, simulate, x0, lower, upper, observations, keys, param_names):
    """Generic least-squares fit of a simulator to observed series."""
    n_points = len(observations[keys[0]])
    scales = {key: max(float(np.max(np.abs(observations[key]))), 1.0)
              for key in keys}

    def residuals(x):
        try:
            sim = simulate(x)
            parts = [(np.asarray(sim[key], dtype=float) - observations[key])
                     / scales[key] for key in keys]
            vector = np.concatenate(parts)
            if not np.all(np.isfinite(vector)):
                raise FloatingPointError("non-finite residual")
            return vector
        except (ValueError, RuntimeError, FloatingPointError,
                OverflowError, KeyError):
            return np.full(len(keys) * n_points, PENALTY)

    result = least_squares(residuals, np.asarray(x0, dtype=float),
                           bounds=(lower, upper), x_scale="jac",
                           max_nfev=MAX_FUN_EVALS)
    fitted = result.x
    sim = simulate(fitted)
    residual_vector = result.fun
    dof = max(residual_vector.size - fitted.size, 1)
    sigma2 = float(np.sum(residual_vector ** 2) / dof)
    try:
        cov = np.linalg.pinv(result.jac.T @ result.jac) * sigma2
        std_errors = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        std_errors = np.full(fitted.size, np.nan)

    rmse = {key: float(np.sqrt(np.mean((np.asarray(sim[key], dtype=float)
                                        - observations[key]) ** 2)))
            for key in keys}
    return {
        "model": name,
        "parameters": {p: float(v) for p, v in zip(param_names, fitted)},
        "std_errors": {p: float(v) for p, v in zip(param_names, std_errors)},
        "rmse": rmse,
        "cost": float(result.cost),
        "success": bool(result.success),
        "message": str(result.message),
        "simulation": {key: np.asarray(sim[key], dtype=float) for key in sim},
        "basic_reproduction_number": None,
        "extra": {},
    }


def estimate_si(observations, population=HUBEI_POPULATION, dt=0.1):
    """Fit the SI transmission rate beta (contact rate r fixed by default)."""
    i0, _ = _initial_state(observations)
    days = len(observations["I"]) - 1
    r_contact = DEFAULT_CONFIG["si"]["r"]

    def simulate(x):
        model = SIModel({"N": population, "beta": float(x[0]), "r": r_contact,
                         "I0": i0, "days": days, "dt": dt})
        return model.run_simulation()

    result = _fit("SI", simulate, [0.02], [1e-8], [10.0], observations,
                  ("I",), ("beta",))
    result["extra"] = {"r": r_contact, "N": population}
    return result


def estimate_sir(observations, population=HUBEI_POPULATION, dt=0.1):
    """Fit beta and gamma of the SIR model."""
    i0, r0 = _initial_state(observations)
    days = len(observations["I"]) - 1

    def simulate(x):
        model = SIRModel({"N": population, "beta": float(x[0]),
                          "gamma": float(x[1]), "I0": i0, "R0": r0,
                          "days": days, "dt": dt})
        return model.run_simulation()

    result = _fit("SIR", simulate, [0.3, 0.1], [1e-8, 1e-6], [10.0, 5.0],
                  observations, ("I", "R"), ("beta", "gamma"))
    beta = result["parameters"]["beta"]
    gamma = result["parameters"]["gamma"]
    result["basic_reproduction_number"] = beta / gamma
    result["extra"] = {"N": population}
    return result


def estimate_seir(observations, population=HUBEI_POPULATION, dt=0.1,
                  r=DEFAULT_CONFIG["seir"]["r"]):
    """Fit beta, sigma and gamma of the SEIR model with contact rate r fixed."""
    i0, r0 = _initial_state(observations)
    days = len(observations["I"]) - 1

    def simulate(x):
        model = SEIRModel({"N": population, "beta": float(x[0]),
                           "sigma": float(x[1]), "gamma": float(x[2]),
                           "r": r, "E0": 0.0, "I0": i0, "R0": r0,
                           "days": days, "dt": dt})
        return model.run_simulation()

    result = _fit("SEIR", simulate, [0.05, 0.2, 0.1],
                  [1e-8, 1e-8, 1e-6], [10.0, 5.0, 5.0],
                  observations, ("I", "R"), ("beta", "sigma", "gamma"))
    beta = result["parameters"]["beta"]
    gamma = result["parameters"]["gamma"]
    result["basic_reproduction_number"] = beta * r / gamma
    result["extra"] = {"r": r, "N": population}
    return result


def estimate_all(observations, population=HUBEI_POPULATION, dt=0.1):
    """Run every estimator; failures are logged and the model is skipped."""
    results = {}
    estimators = (("SI", estimate_si), ("SIR", estimate_sir),
                  ("SEIR", estimate_seir))
    for name, func in estimators:
        try:
            results[name] = func(observations, population, dt)
            LOGGER.info("%s fit finished: %s", name, results[name]["parameters"])
        except (ValueError, RuntimeError, np.linalg.LinAlgError) as exc:
            LOGGER.error("Parameter estimation for %s failed: %s", name, exc)
    return results


def _format_relative(value, error):
    """Relative error in percent, or NaN when the value is zero."""
    if value == 0 or not np.isfinite(error):
        return float("nan")
    return 100.0 * abs(error / value)


def write_estimation_report(results, population, paths):
    """Write the parameter estimation report and return its text."""
    lines = [
        "Parameter estimation results",
        "=" * 60,
        f"Population N used for scaling: {population:,.0f}",
        "Fitted quantities: active infections I(t) and removed counts R(t)",
        "",
    ]
    for name, res in results.items():
        lines.append(f"Model: {name}")
        status = "yes" if res["success"] else "no"
        lines.append(f"  Converged: {status} ({res['message']})")
        lines.append(f"  Cost: {res['cost']:.6g}")
        lines.append("  Parameters (estimate +/- standard error, relative error):")
        for param, value in res["parameters"].items():
            error = res["std_errors"][param]
            rel = _format_relative(value, error)
            rel_text = "n/a" if np.isnan(rel) else f"{rel:.2f}%"
            lines.append(f"    {param} = {value:.6g} +/- {error:.3g} (rel. {rel_text})")
        basic = res.get("basic_reproduction_number")
        if basic is not None:
            lines.append(f"  Basic reproduction number R0: {basic:.4f}")
        rmse_text = ", ".join(f"{k}: {v:,.2f}" for k, v in res["rmse"].items())
        lines.append(f"  RMSE: {rmse_text}")
        lines.append("")
    if not results:
        lines.append("No model could be estimated.")
    text = "\n".join(lines) + "\n"
    write_text_mirrored(text, paths)
    return text
