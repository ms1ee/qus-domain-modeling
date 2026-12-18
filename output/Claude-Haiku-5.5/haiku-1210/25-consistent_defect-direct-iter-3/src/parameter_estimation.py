"""Parameter estimation for SI, SIR and SEIR models fitted to real data.

Models are written in fractional form (N = 1). Fitting uses least squares on the
observed active infections I and cumulative removed R; the initial state is taken
from the first observation. Standard errors come from the Gauss-Newton covariance.
"""

import math

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

from utils import ensure_dir, get_logger, write_lines

logger = get_logger(__name__)


def _si_rhs(t, y, beta):
    s, i = y
    new = beta * s * i
    return [-new, new]


def _sir_rhs(t, y, beta, gamma):
    s, i, r = y
    new = beta * s * i
    return [-new, new - gamma * i, gamma * i]


def _seir_rhs(t, y, beta, sigma, gamma):
    s, e, i, r = y
    new = beta * s * i
    return [-new, new - sigma * e, sigma * e - gamma * i, gamma * i]


MODEL_SPECS = {
    "SI": {
        "rhs": _si_rhs,
        "states": ("S", "I"),
        "params": ("beta",),
        "x0": (0.3,),
        "lower": (0.0,),
        "upper": (5.0,),
        "observed": ("I",),
    },
    "SIR": {
        "rhs": _sir_rhs,
        "states": ("S", "I", "R"),
        "params": ("beta", "gamma"),
        "x0": (0.3, 0.1),
        "lower": (0.0, 0.0),
        "upper": (5.0, 5.0),
        "observed": ("I", "R"),
    },
    "SEIR": {
        "rhs": _seir_rhs,
        "states": ("S", "E", "I", "R"),
        "params": ("beta", "sigma", "gamma"),
        "x0": (0.3, 0.2, 0.1),
        "lower": (0.0, 0.0, 0.0),
        "upper": (5.0, 5.0, 5.0),
        "observed": ("I", "R"),
    },
}


def simulate_model(model_name, params, initial_state, time):
    """Integrate a named model at the given times; returns array (n_states, n_times) or None."""
    spec = MODEL_SPECS[model_name]
    t = np.asarray(time, dtype=float)
    try:
        sol = solve_ivp(
            spec["rhs"],
            (t[0], t[-1]),
            np.asarray(initial_state, dtype=float),
            t_eval=t,
            args=tuple(float(p) for p in params),
            method="LSODA",
            rtol=1e-8,
            atol=1e-12,
        )
    except Exception:  # numerical failure is handled by the caller
        return None
    if not sol.success or sol.y.shape[1] != t.size:
        return None
    return sol.y


def fit_model(model_name, observed, time, population):
    """Least-squares fit of one model.

    observed: dict state -> array of observed fractions (S, E, I, R as available).
    Returns a dict with parameters, standard errors, relative errors (%), fit
    statistics and predicted counts.
    """
    spec = MODEL_SPECS[model_name]
    states = spec["states"]
    y0 = [float(observed[name][0]) for name in states]
    targets = [(states.index(name), np.asarray(observed[name], dtype=float)) for name in spec["observed"]]
    scales = [max(float(np.max(np.abs(obs))), 1e-12) for _, obs in targets]
    n_res = sum(obs.size for _, obs in targets)
    n_par = len(spec["params"])

    def residuals(params):
        traj = simulate_model(model_name, params, y0, time)
        if traj is None:
            return np.full(n_res, 1e3)
        return np.concatenate(
            [(traj[idx] - obs) / scale for (idx, obs), scale in zip(targets, scales)]
        )

    fit = least_squares(
        residuals,
        np.asarray(spec["x0"], dtype=float),
        bounds=(np.asarray(spec["lower"], dtype=float), np.asarray(spec["upper"], dtype=float)),
        method="trf",
        max_nfev=300,
    )
    params = fit.x
    dof = max(n_res - n_par, 1)
    sigma2 = float(np.sum(fit.fun ** 2)) / dof
    try:
        cov = sigma2 * np.linalg.pinv(fit.jac.T @ fit.jac)
        std_errors = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        std_errors = np.full(n_par, np.nan)

    param_dict = {name: float(value) for name, value in zip(spec["params"], params)}
    se_dict = {name: float(value) for name, value in zip(spec["params"], std_errors)}
    rel_dict = {
        name: (se_dict[name] / abs(param_dict[name]) * 100.0 if param_dict[name] != 0 else math.nan)
        for name in spec["params"]
    }

    traj = simulate_model(model_name, params, y0, time)
    predicted = {}
    rmse = {}
    if traj is None:
        logger.warning("%s: final simulation failed", model_name)
    else:
        for name in states:
            predicted[name] = traj[states.index(name)] * population
        for name in spec["observed"]:
            diff = predicted[name] - observed[name] * population
            rmse[name] = float(np.sqrt(np.mean(diff ** 2)))

    r0 = None
    if "gamma" in param_dict and param_dict["gamma"] > 0:
        r0 = param_dict["beta"] / param_dict["gamma"]

    return {
        "model": model_name,
        "params": param_dict,
        "std_errors": se_dict,
        "relative_error_pct": rel_dict,
        "R0": r0,
        "rmse": rmse,
        "cost": float(fit.cost),
        "success": bool(fit.success),
        "message": str(fit.message),
        "predicted": predicted,
        "n_obs": int(n_res),
    }


def estimate_all(processed, population):
    """Fit SI, SIR and SEIR to the processed real data. Returns dict name -> result."""
    observed = {
        name: processed[name].to_numpy(dtype=float) / population for name in ("S", "E", "I", "R")
    }
    time = np.arange(len(processed), dtype=float)
    results = {}
    for name in ("SI", "SIR", "SEIR"):
        try:
            results[name] = fit_model(name, observed, time, population)
            logger.info("%s fit finished: params=%s", name, results[name]["params"])
        except Exception as exc:
            logger.error("%s fit failed: %s", name, exc)
            results[name] = {"model": name, "error": str(exc)}
    return results


def write_parameter_estimation(results, path, population, n_days):
    """Write fitted parameter values, errors and fit statistics to a text file."""
    lines = [
        "Parameter estimation results (Hubei Province COVID-19 data)",
        f"population N = {population}",
        f"observation window = {n_days} days",
        "fitting: least squares on observed I and R; initial state from first record",
        "",
    ]
    for name in ("SI", "SIR", "SEIR"):
        res = results.get(name, {})
        lines.append(f"[{name}]")
        if "error" in res:
            lines.append(f"  estimation failed: {res['error']}")
            lines.append("")
            continue
        for param, value in res["params"].items():
            se = res["std_errors"][param]
            rel = res["relative_error_pct"][param]
            lines.append(f"  {param} = {value:.6f} +/- {se:.6f} (relative error {rel:.2f}%)")
        if res["R0"] is not None:
            lines.append(f"  R0 = beta/gamma = {res['R0']:.4f}")
        for var, value in res["rmse"].items():
            lines.append(f"  RMSE({var}) = {value:.2f} persons")
        lines.append(f"  cost = {res['cost']:.6g}, converged = {res['success']}")
        lines.append(f"  optimizer message: {res['message']}")
        lines.append("")
    write_lines(path, lines)
    return path
