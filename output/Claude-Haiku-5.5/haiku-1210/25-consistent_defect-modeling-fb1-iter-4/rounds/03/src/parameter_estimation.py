"""Parameter estimation for SI, SIR and SEIR models against observed data.

Two estimation algorithms are used for every model:
- scipy.optimize.least_squares (trust-region reflective), and
- scipy.optimize.minimize with the Nelder-Mead simplex method (cross-check).
The better fit (lower sum of squared residuals) is reported as the best estimate
and both are written to the result file. Standard errors come from the
Gauss-Newton covariance approximation  s^2 * (J^T J)^-1.
"""

import logging
from dataclasses import dataclass, field

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares, minimize

logger = logging.getLogger(__name__)


@dataclass
class ParameterEstimate:
    """A fitted parameter with its standard error and estimation method."""

    parameter_name: str
    fitted_value: float
    error: float
    estimation_method: str


@dataclass
class FitResult:
    """Result of fitting one model to observed data."""

    model_name: str
    estimates: list = field(default_factory=list)
    predicted: dict = field(default_factory=dict)
    mse: float = float("nan")
    rmse: float = float("nan")
    best_method: str = ""


# ----------------------------------------------------------------- ODE systems
def _si_rhs(t, y, beta, N):
    S, I = y
    new = beta * S * I / N
    return [-new, new]


def _sir_rhs(t, y, beta, gamma, N):
    S, I, R = y
    new = beta * S * I / N
    return [-new, new - gamma * I, gamma * I]


def _seir_rhs(t, y, beta, sigma, gamma, N):
    S, E, I, R = y
    new = beta * S * I / N
    return [-new, new - sigma * E, sigma * E - gamma * I, gamma * I]


def _solve(rhs, y0, n_days, args):
    """Integrate on daily grid 0..n_days-1; returns None if the solver fails."""
    t_eval = np.arange(n_days, dtype=float)
    try:
        sol = solve_ivp(
            rhs,
            (0.0, float(n_days - 1)),
            y0,
            t_eval=t_eval,
            args=args,
            rtol=1e-6,
            atol=1e-8,
        )
    except Exception as exc:  # pragma: no cover - solver internals
        logger.warning("ODE solver failed: %s", exc)
        return None
    if not sol.success or sol.y.shape[1] != n_days:
        return None
    return sol.y


# ------------------------------------------------------------- residual models
def _si_predict(params, I_obs, N):
    beta = params[0]
    I0 = float(I_obs[0])
    return _solve(_si_rhs, [N - I0, I0], len(I_obs), (beta, N))


def _sir_predict(params, I_obs, R_obs, N):
    beta, gamma = params
    I0 = float(I_obs[0])
    R0 = float(R_obs[0])
    return _solve(_sir_rhs, [N - I0 - R0, I0, R0], len(I_obs), (beta, gamma, N))


def _seir_predict(params, E_obs, I_obs, R_obs, N):
    beta, sigma, gamma = params
    E0 = float(E_obs[0])
    I0 = float(I_obs[0])
    R0 = float(R_obs[0])
    return _solve(
        _seir_rhs, [N - E0 - I0 - R0, E0, I0, R0], len(I_obs), (beta, sigma, gamma, N)
    )


# -------------------------------------------------------------- generic fitter
def _numerical_jacobian(fn, p, eps=1e-6):
    """Forward-difference Jacobian of the residual function at p."""
    p = np.asarray(p, dtype=float)
    f0 = fn(p)
    jac = np.empty((f0.size, p.size))
    for j in range(p.size):
        h = eps * max(1.0, abs(p[j]))
        shifted = p.copy()
        shifted[j] += h
        jac[:, j] = (fn(shifted) - f0) / h
    return jac


def _standard_errors(jac, residuals, n_params):
    """Standard errors from the Gauss-Newton covariance approximation."""
    dof = max(residuals.size - n_params, 1)
    s2 = float(np.sum(residuals ** 2)) / dof
    try:
        covariance = np.linalg.pinv(jac.T @ jac) * s2
        return np.sqrt(np.abs(np.diag(covariance)))
    except np.linalg.LinAlgError:  # pragma: no cover - pinv rarely fails
        return np.full(n_params, np.nan)


def _fit(model_name, param_names, x0, lower, upper, residual_fn, predict_fn, scale):
    """Run least-squares and Nelder-Mead fits and build a FitResult."""
    x0 = np.asarray(x0, dtype=float)
    bounds = (np.asarray(lower, dtype=float), np.asarray(upper, dtype=float))

    def sse(p):
        return float(np.sum(residual_fn(p) ** 2))

    lsq = least_squares(residual_fn, x0, bounds=bounds, method="trf")
    nm = minimize(
        sse,
        x0,
        method="Nelder-Mead",
        bounds=list(zip(lower, upper)),
        options={"maxiter": 4000, "xatol": 1e-8, "fatol": 1e-12},
    )

    candidates = {
        "least_squares (trf)": lsq.x,
        "Nelder-Mead simplex": nm.x,
    }
    best_method = min(candidates, key=lambda name: sse(candidates[name]))
    best_params = candidates[best_method]

    estimates = []
    for method, params in candidates.items():
        residuals = residual_fn(params)
        if method.startswith("least_squares") and np.allclose(params, lsq.x):
            jac = lsq.jac
        else:
            jac = _numerical_jacobian(residual_fn, params)
        errors = _standard_errors(jac, residuals, len(param_names))
        for index, name in enumerate(param_names):
            estimates.append(
                ParameterEstimate(
                    parameter_name=name,
                    fitted_value=float(params[index]),
                    error=float(errors[index]),
                    estimation_method=method,
                )
            )

    residuals = residual_fn(best_params)
    mse = float(np.mean(residuals ** 2)) * scale ** 2
    predicted = predict_fn(best_params)
    if predicted is None:
        logger.warning("Prediction with best parameters failed for %s", model_name)
        predicted = {}
    logger.info(
        "%s fit: %s, RMSE=%.4f",
        model_name,
        ", ".join(f"{n}={v:.6f}" for n, v in zip(param_names, best_params)),
        np.sqrt(mse),
    )
    return FitResult(
        model_name=model_name,
        estimates=estimates,
        predicted=predicted,
        mse=mse,
        rmse=float(np.sqrt(mse)),
        best_method=best_method,
    )


def _check_series(length, minimum=3):
    if length < minimum:
        raise ValueError(f"At least {minimum} observations are required, got {length}")


# ----------------------------------------------------------------- public API
def fit_si(I_obs, N):
    """Fit the SI model (effective transmission rate beta) to infected counts."""
    I_obs = np.asarray(I_obs, dtype=float)
    _check_series(I_obs.size)
    scale = max(1.0, float(np.max(np.abs(I_obs))))

    def residuals(p):
        sim = _si_predict(p, I_obs, N)
        if sim is None:
            return np.full(I_obs.size, 1e3)
        return (sim[1] - I_obs) / scale

    def predict(p):
        sim = _si_predict(p, I_obs, N)
        return None if sim is None else {"S": sim[0], "I": sim[1]}

    return _fit("SI", ["beta"], [0.5], [0.0], [5.0], residuals, predict, scale)


def fit_sir(I_obs, R_obs, N):
    """Fit SIR parameters beta and gamma to infected and removed counts."""
    I_obs = np.asarray(I_obs, dtype=float)
    R_obs = np.asarray(R_obs, dtype=float)
    _check_series(I_obs.size)
    if R_obs.size != I_obs.size:
        raise ValueError("I_obs and R_obs must have the same length")
    scale = max(1.0, float(np.max(np.abs(np.concatenate([I_obs, R_obs])))))

    def residuals(p):
        sim = _sir_predict(p, I_obs, R_obs, N)
        if sim is None:
            return np.full(2 * I_obs.size, 1e3)
        return np.concatenate([(sim[1] - I_obs) / scale, (sim[2] - R_obs) / scale])

    def predict(p):
        sim = _sir_predict(p, I_obs, R_obs, N)
        return None if sim is None else {"S": sim[0], "I": sim[1], "R": sim[2]}

    return _fit(
        "SIR", ["beta", "gamma"], [0.2, 0.1], [0.0, 0.0], [5.0, 2.0],
        residuals, predict, scale,
    )


def fit_seir(E_obs, I_obs, R_obs, N):
    """Fit SEIR parameters beta (effective), sigma and gamma to E, I, R series."""
    E_obs = np.asarray(E_obs, dtype=float)
    I_obs = np.asarray(I_obs, dtype=float)
    R_obs = np.asarray(R_obs, dtype=float)
    _check_series(I_obs.size)
    if E_obs.size != I_obs.size or R_obs.size != I_obs.size:
        raise ValueError("E_obs, I_obs and R_obs must have the same length")
    scale = max(1.0, float(np.max(np.abs(np.concatenate([E_obs, I_obs, R_obs])))))

    def residuals(p):
        sim = _seir_predict(p, E_obs, I_obs, R_obs, N)
        if sim is None:
            return np.full(3 * I_obs.size, 1e3)
        return np.concatenate(
            [(sim[1] - E_obs) / scale, (sim[2] - I_obs) / scale, (sim[3] - R_obs) / scale]
        )

    def predict(p):
        sim = _seir_predict(p, E_obs, I_obs, R_obs, N)
        if sim is None:
            return None
        return {"S": sim[0], "E": sim[1], "I": sim[2], "R": sim[3]}

    return _fit(
        "SEIR",
        ["beta", "sigma", "gamma"],
        [0.5, 0.2, 0.1],
        [0.0, 0.0, 0.0],
        [5.0, 2.0, 2.0],
        residuals,
        predict,
        scale,
    )


def write_parameter_estimation(path, fit_results, notes=None):
    """Write the fitted parameters, errors and fit statistics to a text file."""
    lines = ["Parameter estimation results", "=" * 40]
    for note in notes or []:
        lines.append(note)
    for result in fit_results:
        lines.append("")
        lines.append(f"Model: {result.model_name}")
        lines.append(f"  Best method: {result.best_method}")
        lines.append(f"  RMSE: {result.rmse:.6f}")
        lines.append(f"  MSE:  {result.mse:.6f}")
        for estimate in result.estimates:
            lines.append(
                f"  {estimate.parameter_name} = {estimate.fitted_value:.6f} "
                f"+/- {estimate.error:.6f} (method: {estimate.estimation_method})"
            )
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("Parameter estimation written to %s", path)
    return path
