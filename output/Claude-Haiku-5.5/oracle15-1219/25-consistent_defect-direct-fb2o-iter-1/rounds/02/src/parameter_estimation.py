"""Parameter estimation for the SIR and SEIR models fitted to real data.

Parameters are optimised in log-space with bounded trust-region least squares
(scipy.optimize.least_squares). Standard errors come from the Jacobian at the
optimum (delta method for the log transform).
"""

import logging

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

LOGGER = logging.getLogger(__name__)

SIR_BOUNDS = [(1e-4, 5.0), (1e-4, 5.0)]               # beta, gamma
SEIR_BOUNDS = [(1e-4, 5.0), (1e-3, 5.0), (1e-4, 5.0)]  # beta, sigma, gamma
SIR_GUESSES = [(0.3, 0.1), (1.0, 0.2), (0.1, 0.05)]
SEIR_GUESSES = [(0.5, 0.2, 0.1), (1.0, 0.3, 0.2), (0.3, 0.1, 0.05)]


def _sir_rhs(population, beta, gamma):
    """Right-hand side of the SIR ODE for solve_ivp."""
    def rhs(_t, y):
        s_val, i_val, _r_val = y
        new = beta * s_val * i_val / population
        return [-new, new - gamma * i_val, gamma * i_val]
    return rhs


def _seir_rhs(population, beta, sigma, gamma):
    """Right-hand side of the SEIR ODE for solve_ivp."""
    def rhs(_t, y):
        s_val, e_val, i_val, _r_val = y
        new = beta * s_val * i_val / population
        return [-new, new - sigma * e_val, sigma * e_val - gamma * i_val, gamma * i_val]
    return rhs


def _solve(rhs, y0, t_eval):
    """Integrate an ODE on the given evaluation times; raise RuntimeError on failure."""
    sol = solve_ivp(
        rhs, (t_eval[0], t_eval[-1]), y0, t_eval=t_eval,
        method="LSODA", rtol=1e-6, atol=1e-8,
    )
    if not sol.success or sol.y.shape[1] != t_eval.size:
        raise RuntimeError(f"ODE integration failed: {sol.message}")
    return sol.y


def predict_sir(beta, gamma, population, s0, i0, r0, num_points):
    """Simulate SIR on days 0..num_points-1; returns dict with time, S, I, R."""
    t_eval = np.arange(num_points, dtype=float)
    y = _solve(_sir_rhs(population, beta, gamma), [s0, i0, r0], t_eval)
    return {"time": t_eval, "S": y[0], "I": y[1], "R": y[2]}


def predict_seir(beta, sigma, gamma, population, s0, e0, i0, r0, num_points):
    """Simulate SEIR on days 0..num_points-1; returns dict with time, S, E, I, R."""
    t_eval = np.arange(num_points, dtype=float)
    y = _solve(_seir_rhs(population, beta, sigma, gamma), [s0, e0, i0, r0], t_eval)
    return {"time": t_eval, "S": y[0], "E": y[1], "I": y[2], "R": y[3]}


def _check_series(observed):
    """Validate observed series (equal length, at least 3 finite points)."""
    lengths = {arr.size for arr in observed}
    if len(lengths) != 1:
        raise ValueError("observed series must have equal lengths")
    if lengths.pop() < 3:
        raise ValueError("at least 3 observations are required for fitting")
    for arr in observed:
        if not np.all(np.isfinite(arr)):
            raise ValueError("observed series contain non-finite values")


def _standard_errors(result, params):
    """Standard errors of the parameters (delta method from the log transform)."""
    jac = result.jac
    residual_count, param_count = jac.shape
    dof = max(residual_count - param_count, 1)
    scale = 2.0 * result.cost / dof
    try:
        covariance = scale * np.linalg.pinv(jac.T @ jac)
        se_log = np.sqrt(np.clip(np.diag(covariance), 0.0, None))
    except np.linalg.LinAlgError:
        se_log = np.full(param_count, np.nan)
    return params * se_log


def _fit_parameters(simulate, observed, scales, bounds, guesses):
    """Fit parameters in log-space by least squares over several initial guesses.

    ``simulate(params)`` returns the predicted series aligned with ``observed``.
    Returns (params, predictions, standard_errors, best_least_squares_result).
    """
    lower = np.log([b[0] for b in bounds])
    upper = np.log([b[1] for b in bounds])
    n_residuals = sum(arr.size for arr in observed)

    def residuals(theta):
        params = np.exp(theta)
        try:
            predictions = simulate(params)
            res = np.concatenate([
                (pred - obs) / scale for pred, obs, scale in zip(predictions, observed, scales)
            ])
            if not np.all(np.isfinite(res)):
                raise FloatingPointError("non-finite residuals")
            return res
        except (RuntimeError, FloatingPointError, ValueError, OverflowError):
            # Penalise infeasible parameter sets instead of crashing the optimiser.
            return np.full(n_residuals, 1e3)

    best = None
    for guess in guesses:
        x0 = np.clip(np.log(np.asarray(guess, dtype=float)), lower + 1e-9, upper - 1e-9)
        try:
            result = least_squares(
                residuals, x0, bounds=(lower, upper), method="trf", max_nfev=500
            )
        except (ValueError, RuntimeError) as exc:
            LOGGER.warning("Fit from guess %s failed: %s", guess, exc)
            continue
        if best is None or result.cost < best.cost:
            best = result
    if best is None:
        raise RuntimeError("parameter fitting failed for every initial guess")

    params = np.exp(best.x)
    predictions = simulate(params)
    errors = _standard_errors(best, params)
    return params, predictions, errors, best


def _error_metrics(observed_map, predicted_map):
    """RMSE and MAE for each observed series."""
    metrics = {}
    for name, observed in observed_map.items():
        diff = np.asarray(predicted_map[name]) - np.asarray(observed)
        metrics[f"rmse_{name}"] = float(np.sqrt(np.mean(diff ** 2)))
        metrics[f"mae_{name}"] = float(np.mean(np.abs(diff)))
    return metrics


def estimate_sir_parameters(observed_I, observed_R, population, s0, i0, r0):
    """Fit beta and gamma of the SIR model to observed I and R.

    Returns
    -------
    dict
        Keys: model, parameters, standard_errors, R0, metrics, cost, success,
        message, n_points, predicted (S, I, R arrays).
    """
    obs_i = np.asarray(observed_I, dtype=float)
    obs_r = np.asarray(observed_R, dtype=float)
    _check_series([obs_i, obs_r])
    if population <= 0:
        raise ValueError("population must be positive")
    num = obs_i.size

    def simulate(params):
        beta, gamma = params
        pred = predict_sir(beta, gamma, population, s0, i0, r0, num)
        return [pred["I"], pred["R"]]

    scales = [max(float(np.max(np.abs(obs_i))), 1.0), max(float(np.max(np.abs(obs_r))), 1.0)]
    params, predictions, errors, result = _fit_parameters(
        simulate, [obs_i, obs_r], scales, SIR_BOUNDS, SIR_GUESSES
    )
    beta, gamma = params
    full = predict_sir(beta, gamma, population, s0, i0, r0, num)
    return {
        "model": "SIR",
        "parameters": {"beta": float(beta), "gamma": float(gamma)},
        "standard_errors": {"beta": float(errors[0]), "gamma": float(errors[1])},
        "R0": float(beta / gamma),
        "metrics": _error_metrics({"I": obs_i, "R": obs_r}, {"I": predictions[0], "R": predictions[1]}),
        "cost": float(result.cost),
        "success": bool(result.success),
        "message": str(result.message),
        "n_points": int(num),
        "predicted": full,
    }


def estimate_seir_parameters(observed_I, observed_R, population, s0, e0, i0, r0):
    """Fit beta, sigma and gamma of the SEIR model to observed I and R.

    Returns
    -------
    dict
        Same structure as :func:`estimate_sir_parameters` with sigma included.
    """
    obs_i = np.asarray(observed_I, dtype=float)
    obs_r = np.asarray(observed_R, dtype=float)
    _check_series([obs_i, obs_r])
    if population <= 0:
        raise ValueError("population must be positive")
    num = obs_i.size

    def simulate(params):
        beta, sigma, gamma = params
        pred = predict_seir(beta, sigma, gamma, population, s0, e0, i0, r0, num)
        return [pred["I"], pred["R"]]

    scales = [max(float(np.max(np.abs(obs_i))), 1.0), max(float(np.max(np.abs(obs_r))), 1.0)]
    params, predictions, errors, result = _fit_parameters(
        simulate, [obs_i, obs_r], scales, SEIR_BOUNDS, SEIR_GUESSES
    )
    beta, sigma, gamma = params
    full = predict_seir(beta, sigma, gamma, population, s0, e0, i0, r0, num)
    return {
        "model": "SEIR",
        "parameters": {"beta": float(beta), "sigma": float(sigma), "gamma": float(gamma)},
        "standard_errors": {
            "beta": float(errors[0]), "sigma": float(errors[1]), "gamma": float(errors[2]),
        },
        "R0": float(beta / gamma),
        "metrics": _error_metrics({"I": obs_i, "R": obs_r}, {"I": predictions[0], "R": predictions[1]}),
        "cost": float(result.cost),
        "success": bool(result.success),
        "message": str(result.message),
        "n_points": int(num),
        "predicted": full,
    }


def write_parameter_estimation(results, path):
    """Write fitted parameters, standard errors and errors to a text file."""
    lines = ["Parameter estimation results (fitted to Hubei COVID-19 data)", "=" * 64, ""]
    for result in results:
        lines.append(f"Model: {result['model']}")
        for name, value in result["parameters"].items():
            error = result["standard_errors"].get(name, float("nan"))
            lines.append(f"  {name:<8} = {value:.6f} +/- {error:.6f}")
        lines.append(f"  R0 (basic reproduction number) = {result['R0']:.4f}")
        for key, value in result["metrics"].items():
            lines.append(f"  {key:<12} = {value:.4f}")
        lines.append(f"  optimizer success = {result['success']} ({result['message']})")
        lines.append(f"  number of fitted days = {result['n_points']}")
        lines.append("")
    _write_lines(lines, path)
    return path


def _write_lines(lines, path):
    """Write a list of lines to a UTF-8 text file, creating directories if needed."""
    import os

    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path
