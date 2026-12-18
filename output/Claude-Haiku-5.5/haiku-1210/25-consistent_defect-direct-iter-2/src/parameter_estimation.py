"""Parameter estimation for the SI, SIR and SEIR models using real data.

Fitting uses nonlinear least squares (scipy.optimize.least_squares) with
multi-start initial guesses to reduce convergence problems. Standard errors
are approximated from the Jacobian at the solution.
"""

import logging

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

from models.validation import check_positive

logger = logging.getLogger("parameter_estimation")

MODELS = ("SI", "SIR", "SEIR")
PARAM_NAMES = {"SI": ("beta",), "SIR": ("beta", "gamma"), "SEIR": ("beta", "sigma", "gamma")}
LOWER_BOUNDS = {
    "SI": [0.0],
    "SIR": [0.0, 1e-4],
    "SEIR": [0.0, 1e-3, 1e-4],
}
UPPER_BOUNDS = {
    "SI": [5.0],
    "SIR": [5.0, 2.0],
    "SEIR": [5.0, 2.0, 2.0],
}
INITIAL_GUESSES = {
    "SI": [[0.1], [0.3], [0.6]],
    "SIR": [[b, g] for b in (0.2, 0.5, 1.0) for g in (0.05, 0.1, 0.3)],
    "SEIR": [[b, s, g] for b in (0.2, 0.5, 1.0) for s in (0.1, 0.3) for g in (0.1, 0.3)],
}
STATE_INDEX = {
    "SI": {"S": 0, "I": 1},
    "SIR": {"S": 0, "I": 1, "R": 2},
    "SEIR": {"S": 0, "E": 1, "I": 2, "R": 3},
}


def error_metrics(observed, predicted):
    """Mean squared error, mean absolute error and root mean squared error."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not np.any(mask):
        return {"MSE": float("nan"), "MAE": float("nan"), "RMSE": float("nan")}
    diff = pred[mask] - obs[mask]
    mse = float(np.mean(diff ** 2))
    return {"MSE": mse, "MAE": float(np.mean(np.abs(diff))), "RMSE": float(np.sqrt(mse))}


def _initial_state(model, init):
    if model == "SI":
        return [init["S"], init["I"]]
    if model == "SIR":
        return [init["S"], init["I"], init["R"]]
    return [init["S"], init["E"], init["I"], init["R"]]


def _rhs(model, params, population):
    """Return the right-hand side function f(t, y) for the chosen model."""
    n_pop = float(population)
    if model == "SI":
        beta = params[0]

        def fun(_t, y):
            s_val, i_val = y
            lam = beta * s_val * i_val / n_pop
            return [-lam, lam]

    elif model == "SIR":
        beta, gamma = params[0], params[1]

        def fun(_t, y):
            s_val, i_val, _ = y
            lam = beta * s_val * i_val / n_pop
            return [-lam, lam - gamma * i_val, gamma * i_val]

    else:
        beta, sigma, gamma = params[0], params[1], params[2]

        def fun(_t, y):
            s_val, e_val, i_val, _ = y
            lam = beta * s_val * i_val / n_pop
            return [-lam, lam - sigma * e_val, sigma * e_val - gamma * i_val, gamma * i_val]

    return fun


def predict(model, params, init, t, population):
    """Simulate the model for parameter vector params on the time grid t.

    Returns:
        dict with arrays for the available compartments ("S", "I", optionally "R"),
        or None when the integration fails.
    """
    t = np.asarray(t, dtype=float)
    try:
        sol = solve_ivp(
            _rhs(model, params, population),
            (t[0], t[-1]),
            _initial_state(model, init),
            t_eval=t,
            method="LSODA",
            rtol=1e-6,
            atol=1e-6,
        )
    except Exception as exc:  # numerical failures are treated as infeasible parameters
        logger.debug("Integration failed for %s with %s: %s", model, params, exc)
        return None
    if not sol.success or sol.y.shape[1] != t.size:
        return None
    return {name: sol.y[idx] for name, idx in STATE_INDEX[model].items()}


def _standard_errors(result):
    """Approximate parameter standard errors from the Jacobian at the solution."""
    jac = result.jac
    dof = max(1, result.fun.size - result.x.size)
    scale = 2.0 * result.cost / dof
    try:
        cov = np.linalg.pinv(jac.T @ jac) * scale
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        return np.full(result.x.size, np.nan)


def fit_model(model, t, obs, init, population):
    """Fit one model to observed data by multi-start nonlinear least squares.

    Args:
        model: "SI", "SIR" or "SEIR".
        t: time grid of the training window (must start at day 0).
        obs: dict with observed "I" (and "R" for SIR/SEIR) arrays aligned with t.
        init: dict with initial values for "S", "E", "I", "R".
        population: total population N.

    Returns:
        dict with keys model, params, std_errors, cost, success, n_obs.
    """
    check_positive("Total population N", population)
    t = np.asarray(t, dtype=float)
    fit_keys = ("I",) if model == "SI" else ("I", "R")
    n_res = t.size * len(fit_keys)
    scales = {key: max(1.0, float(np.max(np.abs(obs[key])))) for key in fit_keys}

    def residuals(params):
        pred = predict(model, params, init, t, population)
        if pred is None:
            return np.full(n_res, 1e3)
        return np.concatenate([(pred[key] - obs[key]) / scales[key] for key in fit_keys])

    best = None
    for guess in INITIAL_GUESSES[model]:
        try:
            res = least_squares(
                residuals,
                np.asarray(guess, dtype=float),
                bounds=(LOWER_BOUNDS[model], UPPER_BOUNDS[model]),
                x_scale="jac",
                max_nfev=500,
            )
        except Exception as exc:
            logger.warning("Optimisation from guess %s failed for %s: %s", guess, model, exc)
            continue
        if best is None or res.cost < best.cost:
            best = res
    if best is None:
        raise RuntimeError(f"Parameter estimation failed for model {model}")

    names = PARAM_NAMES[model]
    std = _standard_errors(best)
    return {
        "model": model,
        "params": {name: float(value) for name, value in zip(names, best.x)},
        "std_errors": {name: float(value) for name, value in zip(names, std)},
        "cost": float(best.cost),
        "success": bool(best.success),
        "n_obs": int(n_res),
    }


def _prepare_inputs(processed, population):
    """Extract the time grid, observations and initial conditions from processed data."""
    for col in ("S", "E", "I", "R"):
        if col not in processed.columns:
            raise ValueError(f"Processed data is missing column {col}")
    if len(processed) < 5:
        raise ValueError("Insufficient data for parameter estimation (need at least 5 days)")
    infected = processed["I"].to_numpy(dtype=float)
    removed = processed["R"].to_numpy(dtype=float)
    exposed = processed["E"].to_numpy(dtype=float)
    t = np.arange(len(processed), dtype=float)
    obs = {"I": infected, "R": removed}
    e0 = float(exposed[0])
    r0 = float(removed[0])
    i0 = max(float(infected[0]), 1.0)  # avoid a zero-infection start, which cannot grow
    s0 = max(float(population) - i0 - e0 - r0, 0.0)
    init = {"S": s0, "E": e0, "I": i0, "R": r0}
    return t, obs, init


def estimate_parameters(processed, population, models=MODELS):
    """Fit SI, SIR and SEIR models to the full data set.

    Returns:
        dict model -> fit dict (see fit_model) extended with "prediction" (arrays over
        the full time grid) and "in_sample_errors" (MSE/MAE per observed compartment).
    """
    t, obs, init = _prepare_inputs(processed, population)
    fits = {}
    for model in models:
        try:
            fit = fit_model(model, t, obs, init, population)
        except Exception as exc:
            logger.error("Estimation for %s failed: %s", model, exc)
            fits[model] = {"model": model, "error": str(exc)}
            continue
        vector = [fit["params"][name] for name in PARAM_NAMES[model]]
        prediction = predict(model, vector, init, t, population)
        fit["prediction"] = prediction
        fit["in_sample_errors"] = {
            key: error_metrics(obs[key], prediction[key])
            for key in obs
            if prediction is not None and key in prediction
        }
        fits[model] = fit
    return fits


def holdout_evaluation(processed, population, train_fraction=0.8, models=MODELS):
    """Out-of-sample prediction accuracy: fit on the first part of the data, predict the rest."""
    t, obs, init = _prepare_inputs(processed, population)
    n_train = max(5, int(len(t) * train_fraction))
    results = {}
    for model in models:
        try:
            obs_train = {key: value[:n_train] for key, value in obs.items()}
            fit = fit_model(model, t[:n_train], obs_train, init, population)
        except Exception as exc:
            logger.error("Hold-out estimation for %s failed: %s", model, exc)
            results[model] = {"error": str(exc)}
            continue
        vector = [fit["params"][name] for name in PARAM_NAMES[model]]
        prediction = predict(model, vector, init, t, population)
        if prediction is None:
            results[model] = {"error": "simulation failed"}
            continue
        test = slice(n_train, None)
        errors = {
            key: error_metrics(obs[key][test], prediction[key][test])
            for key in obs
            if key in prediction
        }
        results[model] = {
            "params": fit["params"],
            "n_train": n_train,
            "n_test": len(t) - n_train,
            "errors": errors,
        }
    return results


def _fmt(value):
    if value is None or not np.isfinite(value):
        return "nan"
    return f"{value:.6g}"


def format_parameter_report(fits, population):
    """Build the text content of output/parameter_estimation.txt."""
    lines = [
        "Parameter estimation results (Hubei Province COVID-19 data)",
        f"Total population N = {population:.0f}",
        "Method: nonlinear least squares (scipy.optimize.least_squares), multi-start.",
        "Standard errors: approximated from the Jacobian at the optimum.",
        "Observed data: daily active infected I and cumulative removed R.",
        "",
    ]
    for model in MODELS:
        fit = fits.get(model, {})
        lines.append(f"Model: {model}")
        if "error" in fit:
            lines.append(f"  estimation failed: {fit['error']}")
            lines.append("")
            continue
        for name, value in fit["params"].items():
            se = fit["std_errors"].get(name, float("nan"))
            lines.append(f"  {name} = {_fmt(value)} +/- {_fmt(se)}")
        if "gamma" in fit["params"] and fit["params"]["gamma"] > 0:
            r0 = fit["params"]["beta"] / fit["params"]["gamma"]
            lines.append(f"  basic reproduction number R0 = beta/gamma = {_fmt(r0)}")
        lines.append(f"  least-squares cost = {_fmt(fit['cost'])}")
        lines.append(f"  converged = {fit['success']}")
        for key, errs in fit.get("in_sample_errors", {}).items():
            lines.append(
                f"  in-sample {key}: MSE = {_fmt(errs['MSE'])}, MAE = {_fmt(errs['MAE'])}, RMSE = {_fmt(errs['RMSE'])}"
            )
        lines.append("")
    return lines


def save_parameter_report(fits, population, path):
    """Write the parameter estimation report to disk."""
    from pathlib import Path

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(format_parameter_report(fits, population)), encoding="utf-8")
    return path
