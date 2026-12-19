"""Parameter estimation for the SI, SIR and SEIR models using observed data.

Models are fitted by bounded nonlinear least squares (scipy.optimize.least_squares)
to the first ``train_fraction`` of the observed series.  Standard errors come
from the Jacobian at the solution.  The full trajectory is then predicted so
that prediction accuracy can be evaluated on the held-out days.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares

from settings import RESULTS_DIR, get_logger, write_text_file

logger = get_logger("parameter_estimation")

MODEL_SPECS = {
    "SI": {
        "params": ["k"],
        "bounds": [(0.0, 10.0)],
        "p0": [0.3],
        "states": ["S", "I"],
        "observed": ["I"],
    },
    "SIR": {
        "params": ["beta", "gamma"],
        "bounds": [(0.0, 5.0), (0.0, 5.0)],
        "p0": [0.3, 0.1],
        "states": ["S", "I", "R"],
        "observed": ["I", "R"],
    },
    "SEIR": {
        "params": ["beta", "sigma", "gamma"],
        "bounds": [(0.0, 5.0), (0.0, 5.0), (0.0, 5.0)],
        "p0": [0.3, 0.2, 0.1],
        "states": ["S", "E", "I", "R"],
        "observed": ["E", "I", "R"],
    },
}


def _rhs(y, t, kind: str, params, population: float):
    """Right-hand side of the ODE system for the given model kind."""
    if kind == "SI":
        s, i = y
        flow = params[0] * s * i / population
        return [-flow, flow]
    if kind == "SIR":
        beta, gamma = params
        s, i, r = y
        flow = beta * s * i / population
        return [-flow, flow - gamma * i, gamma * i]
    beta, sigma, gamma = params
    s, e, i, r = y
    flow = beta * s * i / population
    return [-flow, flow - sigma * e, sigma * e - gamma * i, gamma * i]


def _initial_state(kind: str, series: dict, population: float) -> np.ndarray:
    """Initial state vector built from the first observed day."""
    i0 = max(float(series["I"][0]), 1.0)
    r0 = max(float(series["R"][0]), 0.0)
    if kind == "SI":
        return np.array([population - i0, i0])
    if kind == "SIR":
        return np.array([population - i0 - r0, i0, r0])
    e0 = max(float(series["E"][0]), 0.0)
    return np.array([population - e0 - i0 - r0, e0, i0, r0])


def fit_model(kind: str, data, population: float, train_fraction: float = 0.7) -> dict:
    """Fit one model to the observed compartments.

    Parameters
    ----------
    kind:
        "SI", "SIR" or "SEIR".
    data:
        DataFrame (or mapping) with columns/keys S, E, I, R, one row per day.
    population:
        Total population N.
    train_fraction:
        Fraction of days used for fitting; the remaining days are held out.

    Returns
    -------
    dict
        Keys: model, params, std_errors, success, cost, n_train, train_rmse,
        observed_names, observed, predicted (full length), t, R0 (if defined).
    """
    if kind not in MODEL_SPECS:
        raise ValueError(f"unknown model '{kind}'")
    if not (0.0 < train_fraction < 1.0):
        raise ValueError("train_fraction must lie strictly between 0 and 1")
    if population <= 0:
        raise ValueError("abnormal population value: population must be positive")
    spec = MODEL_SPECS[kind]
    series = {k: np.asarray(data[k], dtype=float) for k in ("S", "E", "I", "R")}
    total = len(series["I"])
    if total < 10:
        raise ValueError("at least 10 observations are required for parameter estimation")

    n_train = max(5, min(total - 1, int(round(total * train_fraction))))
    t = np.arange(total, dtype=float)
    obs_names = spec["observed"]
    obs = np.column_stack([series[name] for name in obs_names])
    scale = np.maximum(np.max(np.abs(obs[:n_train]), axis=0), 1.0)
    y0 = _initial_state(kind, series, population)
    state_idx = [spec["states"].index(name) for name in obs_names]

    def predict(params, n_points):
        with np.errstate(all="ignore"):
            sol = odeint(_rhs, y0, t[:n_points],
                         args=(kind, np.asarray(params, dtype=float), float(population)))
        if sol.shape[0] != n_points or not np.all(np.isfinite(sol)):
            return None
        return sol[:, state_idx]

    def residuals(params):
        pred = predict(params, n_train)
        if pred is None:
            return np.full(n_train * len(obs_names), 1e3)
        return ((pred - obs[:n_train]) / scale).ravel()

    lower = [b[0] for b in spec["bounds"]]
    upper = [b[1] for b in spec["bounds"]]
    result = least_squares(residuals, np.array(spec["p0"], dtype=float),
                           bounds=(lower, upper), method="trf",
                           x_scale="jac", max_nfev=2000)
    params = result.x
    dof = max(1, result.fun.size - params.size)
    sigma2 = 2.0 * result.cost / dof
    try:
        cov = np.linalg.pinv(result.jac.T @ result.jac) * sigma2
        std_errors = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        logger.warning("covariance could not be computed for %s", kind)
        std_errors = np.full(params.size, np.nan)

    predicted = predict(params, total)
    if predicted is None:
        logger.warning("%s fit produced a non-finite trajectory", kind)
        predicted = np.full(obs.shape, np.nan)
    train_rmse = {
        name: float(np.sqrt(np.mean((predicted[:n_train, j] - obs[:n_train, j]) ** 2)))
        for j, name in enumerate(obs_names)
    }
    param_dict = {name: float(v) for name, v in zip(spec["params"], params)}
    se_dict = {name: float(v) for name, v in zip(spec["params"], std_errors)}
    fit = {
        "model": kind,
        "params": param_dict,
        "std_errors": se_dict,
        "success": bool(result.success),
        "cost": float(result.cost),
        "n_train": n_train,
        "train_rmse": train_rmse,
        "observed_names": list(obs_names),
        "observed": obs,
        "predicted": predicted,
        "t": t,
    }
    if "beta" in param_dict and "gamma" in param_dict:
        gamma = param_dict["gamma"]
        fit["R0"] = float("inf") if gamma <= 0 else param_dict["beta"] / gamma
    logger.info("%s fit: %s (success=%s)", kind, param_dict, fit["success"])
    return fit


def write_estimation_report(fits: dict, path: Path = RESULTS_DIR / "parameter_estimation.txt") -> None:
    """Write fitted parameters, standard errors and training errors to a text file."""
    lines = [
        "Parameter estimation results",
        "Models were fitted by bounded least squares on the first part of the",
        "observed series (train fraction is given per model by n_train).",
        "",
    ]
    for kind, fit in fits.items():
        lines.append(f"Model: {kind}")
        for name, value in fit["params"].items():
            se = fit["std_errors"][name]
            lines.append(f"  {name} = {value:.6f} +/- {se:.6f} (standard error)")
        if "R0" in fit:
            r0 = fit["R0"]
            r0_text = "inf" if math.isinf(r0) else f"{r0:.4f}"
            lines.append(f"  R0 = beta / gamma = {r0_text}")
        lines.append(f"  n_train = {fit['n_train']} days, success = {fit['success']}, "
                     f"cost = {fit['cost']:.6g}")
        for name, rmse in fit["train_rmse"].items():
            lines.append(f"  training RMSE ({name}) = {rmse:.4f}")
        lines.append("")
    write_text_file(path, lines)
    logger.info("parameter estimation report written to %s", path)
