"""Parameter estimation for SI, SIR and SEIR models fitted to observed data.

Fitting uses bounded nonlinear least squares on scaled residuals. Standard
errors come from the Jacobian at the optimum (linearised approximation).
"""

import logging

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares

logger = logging.getLogger(__name__)


def compute_mse(observed, predicted):
    """Mean squared error between two equally long sequences."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: {obs.shape} vs {pred.shape}")
    return float(np.mean((obs - pred) ** 2))


def compute_mae(observed, predicted):
    """Mean absolute error between two equally long sequences."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: {obs.shape} vs {pred.shape}")
    return float(np.mean(np.abs(obs - pred)))


def _si_rhs(y, t, k, N):
    """SI right-hand side for the infected compartment (S = N - I)."""
    I = y[0]
    S = N - I
    return [k * S * I / N]


def _sir_rhs(y, t, beta, gamma, N):
    """SIR right-hand side."""
    S, I, _ = y
    new = beta * S * I / N
    return [-new, new - gamma * I, gamma * I]


def _seir_rhs(y, t, k, sigma, gamma, N):
    """SEIR right-hand side with effective transmission coefficient k."""
    S, E, I, _ = y
    force = k * S * I / N
    return [-force, force - sigma * E, sigma * E - gamma * I, gamma * I]


def _check_series(*arrays):
    """Ensure observation arrays have equal length, are finite and non-trivial."""
    lengths = {arr.size for arr in arrays}
    if len(lengths) != 1:
        raise ValueError("observation series must have equal lengths")
    if arrays[0].size < 3:
        raise ValueError("at least 3 observations are required for fitting")
    for arr in arrays:
        if not np.all(np.isfinite(arr)):
            raise ValueError("observations contain non-finite values")


def _least_squares_fit(simulate, observations, x0, lower, upper):
    """Fit parameters by bounded least squares.

    Args:
        simulate: Callable params -> list of predicted arrays (one per series).
        observations: List of observed arrays.
        x0: Initial parameter guess (strictly inside bounds).
        lower, upper: Parameter bounds.

    Returns:
        dict with "params", "std_errors", "success", "message", "cost", "predictions".
    """
    scales = [max(float(np.max(np.abs(obs))), 1.0) for obs in observations]

    def residual(p):
        preds = simulate(p)
        parts = [
            (np.asarray(pred, dtype=float) - np.asarray(obs, dtype=float)) / scale
            for pred, obs, scale in zip(preds, observations, scales)
        ]
        return np.nan_to_num(np.concatenate(parts), nan=1e6, posinf=1e6, neginf=-1e6)

    result = least_squares(
        residual,
        np.asarray(x0, dtype=float),
        bounds=(np.asarray(lower, dtype=float), np.asarray(upper, dtype=float)),
        xtol=1e-10,
        ftol=1e-10,
        gtol=1e-10,
        max_nfev=500,
    )
    params = result.x
    fun = result.fun
    dof = max(fun.size - params.size, 1)
    s2 = float(fun @ fun) / dof
    try:
        cov = np.linalg.pinv(result.jac.T @ result.jac) * s2
        std_errors = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        std_errors = np.full(params.size, np.nan)
    return {
        "params": params,
        "std_errors": std_errors,
        "success": bool(result.success),
        "message": str(result.message),
        "cost": float(result.cost),
        "predictions": [np.asarray(p, dtype=float) for p in simulate(params)],
    }


def _build_result(model, names, fit, series_names, observations, extra=None):
    """Assemble the standard result dictionary for one fitted model."""
    params = {n: float(v) for n, v in zip(names, fit["params"])}
    std_errors = {n: float(e) for n, e in zip(names, fit["std_errors"])}
    relative = {}
    for name in names:
        value = params[name]
        err = std_errors[name]
        relative[name] = float(100.0 * err / abs(value)) if value != 0 and np.isfinite(err) else float("nan")
    predictions = dict(zip(series_names, fit["predictions"]))
    mse = {s: compute_mse(obs, predictions[s]) for s, obs in zip(series_names, observations)}
    mae = {s: compute_mae(obs, predictions[s]) for s, obs in zip(series_names, observations)}
    result = {
        "model": model,
        "params": params,
        "std_errors": std_errors,
        "relative_errors_percent": relative,
        "success": fit["success"],
        "message": fit["message"],
        "cost": fit["cost"],
        "predictions": predictions,
        "mse": mse,
        "mae": mae,
    }
    if extra:
        result.update(extra)
    return result


def fit_si(population, infected, initial_guess=0.1):
    """Estimate the effective transmission coefficient k = beta * r of the SI model."""
    N = float(population)
    I = np.asarray(infected, dtype=float)
    _check_series(I)
    t = np.arange(I.size, dtype=float)

    def simulate(p):
        sol = odeint(_si_rhs, [I[0]], t, args=(p[0], N))
        return [sol[:, 0]]

    fit = _least_squares_fit(simulate, [I], [initial_guess], [1e-6], [10.0])
    logger.info("SI fit: beta_r=%.6f", fit["params"][0])
    return _build_result("SI", ["beta_r"], fit, ["I"], [I])


def fit_sir(population, infected, recovered, initial_guess=(0.2, 0.1)):
    """Estimate beta and gamma of the SIR model from I and R series."""
    N = float(population)
    I = np.asarray(infected, dtype=float)
    R = np.asarray(recovered, dtype=float)
    _check_series(I, R)
    t = np.arange(I.size, dtype=float)
    y0 = [N - I[0] - R[0], I[0], R[0]]

    def simulate(p):
        sol = odeint(_sir_rhs, y0, t, args=(p[0], p[1], N))
        return [sol[:, 1], sol[:, 2]]

    fit = _least_squares_fit(simulate, [I, R], initial_guess, [1e-6, 1e-6], [5.0, 5.0])
    beta, gamma = fit["params"]
    logger.info("SIR fit: beta=%.6f gamma=%.6f", beta, gamma)
    return _build_result(
        "SIR", ["beta", "gamma"], fit, ["I", "R"], [I, R],
        extra={"R0": float(beta / gamma)},
    )


def fit_seir(population, exposed, infected, recovered, initial_guess=(0.6, 0.1, 0.1)):
    """Estimate beta_r (= beta*r), sigma and gamma of the SEIR model.

    The exposed series is used only to initialise the model (it is a proxy).
    """
    N = float(population)
    E = np.asarray(exposed, dtype=float)
    I = np.asarray(infected, dtype=float)
    R = np.asarray(recovered, dtype=float)
    _check_series(E, I, R)
    t = np.arange(I.size, dtype=float)
    y0 = [N - E[0] - I[0] - R[0], E[0], I[0], R[0]]

    def simulate(p):
        sol = odeint(_seir_rhs, y0, t, args=(p[0], p[1], p[2], N))
        return [sol[:, 2], sol[:, 3]]

    fit = _least_squares_fit(
        simulate, [I, R], initial_guess,
        [1e-6, 1e-3, 1e-3], [10.0, 2.0, 2.0],
    )
    beta_r, sigma, gamma = fit["params"]
    logger.info("SEIR fit: beta_r=%.6f sigma=%.6f gamma=%.6f", beta_r, sigma, gamma)
    return _build_result(
        "SEIR", ["beta_r", "sigma", "gamma"], fit, ["I", "R"], [I, R],
        extra={"R0": float(beta_r / gamma)},
    )


def write_estimation_report(results, path, population):
    """Write fitted parameters, errors and goodness-of-fit to a text file."""
    lines = [
        "Parameter estimation results",
        f"Population N = {population}",
        "Estimates are reported as value +/- standard error (relative error in %).",
        "",
    ]
    for res in results:
        lines.append(f"Model: {res['model']}")
        lines.append(f"  Converged: {res['success']} ({res['message']})")
        for name, value in res["params"].items():
            err = res["std_errors"][name]
            rel = res["relative_errors_percent"][name]
            lines.append(f"  {name} = {value:.6f} +/- {err:.6f} (relative error {rel:.2f}%)")
        if "R0" in res:
            lines.append(f"  R0 = {res['R0']:.4f}")
        for series in res["mse"]:
            lines.append(
                f"  fit on {series}: MSE = {res['mse'][series]:.6g}, MAE = {res['mae'][series]:.6g}"
            )
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    logger.info("parameter estimation report written to %s", path)
    return path
