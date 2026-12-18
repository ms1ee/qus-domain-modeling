"""Least-squares parameter estimation for SIR and SEIR models fitted to observed data."""

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares


def _sir_rhs(y, _t, beta, gamma):
    s, i, _r = y
    new = beta * s * i
    return [-new, new - gamma * i, gamma * i]


def _seir_rhs(y, _t, beta, sigma, gamma):
    s, e, i, _r = y
    new = beta * s * i
    return [-new, new - sigma * e, sigma * e - gamma * i, gamma * i]


def _series(*arrays):
    """Convert input series to float arrays and check their basic integrity."""
    converted = [np.asarray(a, dtype=float) for a in arrays]
    length = len(converted[0])
    if length < 3:
        raise ValueError("at least 3 observations are required for parameter estimation")
    for arr in converted:
        if len(arr) != length:
            raise ValueError("observed series must have equal lengths")
        if not np.all(np.isfinite(arr)):
            raise ValueError("observed series contain non-finite values")
    return converted


def _standard_errors(result):
    """Standard errors of the fitted parameters from the Gauss-Newton approximation."""
    jac = result.jac
    residual = result.fun
    dof = max(1, residual.size - result.x.size)
    sigma2 = float(residual @ residual) / dof
    cov = np.linalg.pinv(jac.T @ jac) * sigma2
    return np.sqrt(np.clip(np.diag(cov), 0.0, None))


def estimate_sir(i_obs, r_obs, population):
    """Fit beta and gamma of the SIR model to observed active (I) and removed (R) counts.

    The fit is performed on population fractions for numerical stability; the
    returned curves are in persons.
    """
    i_obs, r_obs = _series(i_obs, r_obs)
    if population <= 0:
        raise ValueError("population must be positive")
    i_frac = i_obs / population
    r_frac = r_obs / population
    i0 = i_frac[0]
    r0 = r_frac[0]
    y0 = [1.0 - i0 - r0, i0, r0]
    t = np.arange(len(i_frac), dtype=float)

    def simulate(params):
        return odeint(_sir_rhs, y0, t, args=(params[0], params[1]))

    def residuals(params):
        sol = simulate(params)
        return np.concatenate([sol[:, 1] - i_frac, sol[:, 2] - r_frac])

    result = least_squares(
        residuals,
        x0=[0.3, 0.1],
        bounds=([0.0, 0.0], [10.0, 10.0]),
        xtol=1e-10,
        ftol=1e-10,
        gtol=1e-10,
        max_nfev=2000,
    )
    sol = simulate(result.x)
    beta, gamma = float(result.x[0]), float(result.x[1])
    errors = _standard_errors(result)
    return {
        "model": "SIR",
        "names": ["beta", "gamma"],
        "values": [beta, gamma],
        "errors": errors.tolist(),
        "R0": beta / gamma if gamma > 0 else float("inf"),
        "rmse": float(np.sqrt(np.mean(result.fun ** 2)) * population),
        "success": bool(result.success),
        "message": str(result.message),
        "fitted_I": sol[:, 1] * population,
        "fitted_R": sol[:, 2] * population,
    }


def estimate_seir(i_obs, r_obs, e_obs, population):
    """Fit the effective contact rate beta*r, sigma and gamma of the SEIR model.

    Exposed counts are used only for the initial condition; the fit targets I and R.
    """
    i_obs, r_obs, e_obs = _series(i_obs, r_obs, e_obs)
    if population <= 0:
        raise ValueError("population must be positive")
    i_frac = i_obs / population
    r_frac = r_obs / population
    e0 = e_obs[0] / population
    i0 = i_frac[0]
    r0 = r_frac[0]
    y0 = [1.0 - e0 - i0 - r0, e0, i0, r0]
    t = np.arange(len(i_frac), dtype=float)

    def simulate(params):
        return odeint(_seir_rhs, y0, t, args=(params[0], params[1], params[2]))

    def residuals(params):
        sol = simulate(params)
        return np.concatenate([sol[:, 2] - i_frac, sol[:, 3] - r_frac])

    result = least_squares(
        residuals,
        x0=[0.5, 0.2, 0.1],
        bounds=([0.0, 0.0, 0.0], [10.0, 1.0, 1.0]),
        xtol=1e-10,
        ftol=1e-10,
        gtol=1e-10,
        max_nfev=2000,
    )
    sol = simulate(result.x)
    beta, sigma, gamma = (float(v) for v in result.x)
    errors = _standard_errors(result)
    return {
        "model": "SEIR",
        "names": ["beta_times_r", "sigma", "gamma"],
        "values": [beta, sigma, gamma],
        "errors": errors.tolist(),
        "R0": beta / gamma if gamma > 0 else float("inf"),
        "rmse": float(np.sqrt(np.mean(result.fun ** 2)) * population),
        "success": bool(result.success),
        "message": str(result.message),
        "fitted_I": sol[:, 2] * population,
        "fitted_R": sol[:, 3] * population,
    }


def write_estimation_report(path, sir_result, seir_result, extra_lines=None):
    """Write fitted values, standard errors and relative errors to a text file."""
    lines = ["Parameter estimation results", "=" * 40, ""]
    for result in (sir_result, seir_result):
        lines.append(f"Model: {result['model']}")
        for name, value, error in zip(result["names"], result["values"], result["errors"]):
            relative = abs(error / value) * 100.0 if value != 0 else float("nan")
            lines.append(
                f"  {name:<14} fitted = {value:.6f}   error = {error:.6f}   relative error = {relative:.2f}%"
            )
        lines.append(f"  R0 (estimated) = {result['R0']:.4f}")
        lines.append(f"  RMSE (persons) = {result['rmse']:.2f}")
        lines.append(f"  converged = {result['success']} ({result['message']})")
        lines.append("")
    lines.append("Note: the SEIR parameters beta*r, sigma and gamma are only partly identifiable")
    lines.append("from I and R data; errors are linearised standard errors.")
    if extra_lines:
        lines.append("")
        lines.extend(extra_lines)
    import os

    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path
