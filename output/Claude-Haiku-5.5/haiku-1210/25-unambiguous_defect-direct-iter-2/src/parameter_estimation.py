"""Least-squares parameter estimation for the SI, SIR and SEIR models."""

import logging
import os

import numpy as np
from scipy.optimize import least_squares

from io_utils import write_text
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

DEFAULT_DT = 0.5
PARAMETER_NAMES = {
    "SI": ("beta",),
    "SIR": ("beta", "gamma"),
    "SEIR": ("beta", "sigma", "gamma"),
}
# Bounds and multi-start points for the bounded trust-region solver.
SEARCH_SPACE = {
    "SI": {"lower": [1e-6], "upper": [50.0],
           "starts": [[0.05], [0.5], [2.0]]},
    "SIR": {"lower": [1e-4, 1e-4], "upper": [10.0, 5.0],
            "starts": [[0.1, 0.05], [0.3, 0.1], [1.0, 0.2], [0.05, 0.02]]},
    "SEIR": {"lower": [1e-6, 1e-3, 1e-4], "upper": [50.0, 5.0, 5.0],
             "starts": [[0.3, 0.1, 0.1], [0.8, 0.2, 0.2],
                        [0.1, 0.05, 0.05]]},
}


def simulate_model(model_name, params, population, initial, days,
                   dt=DEFAULT_DT):
    """Simulate a model with explicit parameters and initial counts.

    ``initial`` maps "E", "I", "R" to counts.  The initial infected count is
    floored at 1 so that the epidemic can start.  The effective contact
    rate is folded into ``beta`` (``r`` = 1) for SI and SEIR.
    Returns a dict with numpy arrays for the compartments that model has.
    """
    i0 = max(float(initial.get("I", 0.0)), 1.0)
    e0 = max(float(initial.get("E", 0.0)), 0.0)
    r0 = max(float(initial.get("R", 0.0)), 0.0)
    if model_name == "SI":
        cfg = {"N": population, "beta": params["beta"], "r": 1.0,
               "S0": population - i0, "I0": i0, "days": days, "dt": dt}
        return SIModel(cfg).run_simulation()
    if model_name == "SIR":
        cfg = {"N": population, "beta": params["beta"],
               "gamma": params["gamma"], "I0": i0, "R0": r0,
               "S0": population - i0 - r0, "days": days, "dt": dt}
        return SIRModel(cfg).run_simulation()
    if model_name == "SEIR":
        cfg = {"N": population, "beta": params["beta"],
               "sigma": params["sigma"], "gamma": params["gamma"], "r": 1.0,
               "S0": population - e0 - i0 - r0, "E0": e0, "I0": i0,
               "R0": r0, "days": days, "dt": dt}
        return SEIRModel(cfg).run_simulation()
    raise ValueError(f"unknown model {model_name!r}")


def _as_array(values, label):
    """Convert observations to a finite 1-D float array."""
    array = np.asarray(values, dtype=float).ravel()
    if array.size < 3:
        raise ValueError(f"{label} series needs at least 3 points")
    if not np.all(np.isfinite(array)):
        raise ValueError(f"{label} series contains non-finite values")
    return array


def _check_same_length(*arrays):
    """Raise ValueError unless all observation arrays have equal length."""
    if len({a.size for a in arrays}) != 1:
        raise ValueError("observation series must have equal lengths")


def _scale(*arrays):
    """Residual scale: the largest observed magnitude (at least 1)."""
    peak = max(float(np.max(np.abs(a))) for a in arrays)
    return max(peak, 1.0)


def _multi_start_fit(name, residual_fn):
    """Run bounded least squares from several starts; keep the best."""
    space = SEARCH_SPACE[name]
    lower = np.array(space["lower"], dtype=float)
    upper = np.array(space["upper"], dtype=float)
    best = None
    for start in space["starts"]:
        x0 = np.clip(np.array(start, dtype=float), lower, upper)
        try:
            result = least_squares(residual_fn, x0, bounds=(lower, upper),
                                   xtol=1e-10, ftol=1e-10, gtol=1e-10,
                                   max_nfev=500)
        except ValueError as exc:
            logger.warning("%s fit from start %s failed: %s", name, start, exc)
            continue
        if best is None or result.cost < best.cost:
            best = result
    if best is None:
        raise ValueError(f"{name} parameter estimation failed for all starts")
    return best


def _standard_errors(result):
    """Approximate standard errors from the Jacobian at the solution."""
    jac = np.asarray(result.jac, dtype=float)
    n_obs = np.asarray(result.fun).size
    n_par = np.asarray(result.x).size
    dof = max(n_obs - n_par, 1)
    sigma2 = 2.0 * float(result.cost) / dof
    covariance = np.linalg.pinv(jac.T @ jac) * sigma2
    return np.sqrt(np.clip(np.diag(covariance), 0.0, None))


def _rmse(observed, predicted):
    """Root mean squared error over all series combined."""
    diffs = np.concatenate([np.asarray(p) - np.asarray(o)
                            for o, p in zip(observed, predicted)])
    return float(np.sqrt(np.mean(diffs ** 2)))


def _r_squared(observed, predicted):
    """Coefficient of determination of one series."""
    observed = np.asarray(observed, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    ss_tot = float(np.sum((observed - observed.mean()) ** 2))
    if ss_tot == 0:
        return float("nan")
    ss_res = float(np.sum((observed - predicted) ** 2))
    return 1.0 - ss_res / ss_tot


def _package(name, result, observed, predicted, extra=None):
    """Assemble the fit summary dictionary."""
    names = PARAMETER_NAMES[name]
    errors = _standard_errors(result)
    summary = {
        "model": name,
        "parameters": {n: float(v) for n, v in zip(names, result.x)},
        "standard_errors": {n: float(e) for n, e in zip(names, errors)},
        "rmse": _rmse(observed, predicted),
        "r_squared": _r_squared(observed[0], predicted[0]),
        "converged": bool(result.success),
        "cost": float(result.cost),
    }
    if extra:
        summary.update(extra)
    return summary


def fit_si(I_obs, population, dt=DEFAULT_DT):
    """Estimate the effective transmission rate of the SI model."""
    I_obs = _as_array(I_obs, "I")
    days = I_obs.size - 1
    initial = {"I": I_obs[0]}
    scale = _scale(I_obs)

    def residual(p):
        pred = simulate_model("SI", {"beta": p[0]}, population, initial,
                              days, dt)
        return (pred["I"] - I_obs) / scale

    result = _multi_start_fit("SI", residual)
    params = {"beta": float(result.x[0])}
    pred = simulate_model("SI", params, population, initial, days, dt)
    return _package("SI", result, [I_obs], [pred["I"]])


def fit_sir(I_obs, R_obs, population, dt=DEFAULT_DT):
    """Estimate beta and gamma of the SIR model from I and R series."""
    I_obs = _as_array(I_obs, "I")
    R_obs = _as_array(R_obs, "R")
    _check_same_length(I_obs, R_obs)
    days = I_obs.size - 1
    initial = {"I": I_obs[0], "R": R_obs[0]}
    scale = _scale(I_obs, R_obs)

    def residual(p):
        pred = simulate_model("SIR", {"beta": p[0], "gamma": p[1]},
                              population, initial, days, dt)
        return np.concatenate([pred["I"] - I_obs,
                               pred["R"] - R_obs]) / scale

    result = _multi_start_fit("SIR", residual)
    params = {"beta": float(result.x[0]), "gamma": float(result.x[1])}
    pred = simulate_model("SIR", params, population, initial, days, dt)
    extra = {"basic_reproduction_number": params["beta"] / params["gamma"]}
    return _package("SIR", result, [I_obs, R_obs], [pred["I"], pred["R"]],
                    extra)


def fit_seir(E_obs, I_obs, R_obs, population, dt=DEFAULT_DT):
    """Estimate beta_eff, sigma and gamma of the SEIR model."""
    E_obs = _as_array(E_obs, "E")
    I_obs = _as_array(I_obs, "I")
    R_obs = _as_array(R_obs, "R")
    _check_same_length(E_obs, I_obs, R_obs)
    days = I_obs.size - 1
    initial = {"E": E_obs[0], "I": I_obs[0], "R": R_obs[0]}
    scale = _scale(E_obs, I_obs, R_obs)

    def residual(p):
        pred = simulate_model("SEIR",
                              {"beta": p[0], "sigma": p[1], "gamma": p[2]},
                              population, initial, days, dt)
        return np.concatenate([pred["E"] - E_obs, pred["I"] - I_obs,
                               pred["R"] - R_obs]) / scale

    result = _multi_start_fit("SEIR", residual)
    params = {"beta": float(result.x[0]), "sigma": float(result.x[1]),
              "gamma": float(result.x[2])}
    pred = simulate_model("SEIR", params, population, initial, days, dt)
    extra = {"basic_reproduction_number": params["beta"] / params["gamma"]}
    return _package("SEIR", result, [E_obs, I_obs, R_obs],
                    [pred["E"], pred["I"], pred["R"]], extra)


def estimate_all(arrays, population, dt=DEFAULT_DT):
    """Fit SI, SIR and SEIR to the series in ``arrays`` (keys E, I, R).

    A model whose fit fails maps to None instead of aborting the others.
    """
    results = {}
    tasks = {
        "SI": lambda: fit_si(arrays["I"], population, dt),
        "SIR": lambda: fit_sir(arrays["I"], arrays["R"], population, dt),
        "SEIR": lambda: fit_seir(arrays["E"], arrays["I"], arrays["R"],
                                 population, dt),
    }
    for name, task in tasks.items():
        try:
            results[name] = task()
        except (ValueError, np.linalg.LinAlgError) as exc:
            logger.error("Parameter estimation for %s failed: %s", name, exc)
            results[name] = None
    return results


def format_estimates(results, population):
    """Return the text lines describing the fitted parameters."""
    lines = [f"Parameter estimation (Hubei Province, N = {population:.0f})",
             "Values are reported as estimate +/- standard error.", ""]
    for name in ("SI", "SIR", "SEIR"):
        fit = results.get(name)
        if fit is None:
            lines.append(f"Model: {name} -- estimation failed")
            lines.append("")
            continue
        lines.append(f"Model: {name}")
        for pname, value in fit["parameters"].items():
            error = fit["standard_errors"][pname]
            lines.append(f"  {pname} = {value:.6f} +/- {error:.6f}")
        if "basic_reproduction_number" in fit:
            lines.append(f"  R0 = {fit['basic_reproduction_number']:.4f}")
        lines.append(f"  RMSE = {fit['rmse']:.4f}")
        lines.append(f"  R^2 (infectious series) = {fit['r_squared']:.4f}")
        lines.append(f"  converged = {fit['converged']}, cost = {fit['cost']:.6g}")
        lines.append("")
    return lines


def write_parameter_estimation(results, population, path):
    """Write the parameter estimation report to ``path``."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    return write_text(path, format_estimates(results, population))
