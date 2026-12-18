"""Least-squares parameter estimation for SI, SIR and SEIR models.

Models are integrated with a fixed-step RK4 scheme. Parameters are fitted to
the observed cumulative confirmed, active infectious and removed series.
Standard errors come from the Gauss-Newton approximation at the optimum.
"""

import math

import numpy as np
from scipy.optimize import least_squares

STEPS_PER_DAY = 4


def integrate_rk4(rhs, y0, days, steps_per_day=STEPS_PER_DAY):
    """Integrate dy/dt = rhs(y) for ``days`` days; returns array (days+1, dim)."""
    h = 1.0 / steps_per_day
    y = np.asarray(y0, dtype=float)
    path = np.empty((days + 1, y.size))
    path[0] = y
    for day in range(1, days + 1):
        for _ in range(steps_per_day):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        path[day] = y
    return path


def simulate_si(beta, population, i0, days):
    """SI path; columns are S and I."""
    def rhs(y):
        s, i = y
        flow = beta * s * i / population
        return np.array([-flow, flow])
    return integrate_rk4(rhs, [population - i0, i0], days)


def simulate_sir(beta, gamma, population, i0, r0, days):
    """SIR path; columns are S, I and R."""
    def rhs(y):
        s, i, _ = y
        flow = beta * s * i / population
        return np.array([-flow, flow - gamma * i, gamma * i])
    return integrate_rk4(rhs, [population - i0 - r0, i0, r0], days)


def simulate_seir(beta, sigma, gamma, population, e0, i0, r0, days):
    """SEIR path; columns are S, E, I and R (beta is the effective beta*r)."""
    def rhs(y):
        s, e, i, _ = y
        flow = beta * s * i / population
        return np.array([-flow, flow - sigma * e, sigma * e - gamma * i, gamma * i])
    return integrate_rk4(rhs, [population - e0 - i0 - r0, e0, i0, r0], days)


def observed_from_daily(daily, population):
    """Build the observed-series dictionary used by the fitting functions."""
    return {
        "N": int(population),
        "days": len(daily) - 1,
        "cumulative": daily["cumulative_confirmed"].to_numpy(dtype=float),
        "infectious": daily["I"].to_numpy(dtype=float),
        "removed": daily["R"].to_numpy(dtype=float),
        "exposed": daily["E"].to_numpy(dtype=float),
    }


def _least_squares_fit(residual, x0, lower, upper, names):
    """Run bounded least squares and compute parameter standard errors."""
    result = least_squares(
        residual, np.asarray(x0, dtype=float), bounds=(lower, upper),
        x_scale="jac", max_nfev=5000,
    )
    n_obs = result.fun.size
    n_par = len(names)
    dof = max(n_obs - n_par, 1)
    sigma2 = float(np.sum(result.fun ** 2)) / dof
    try:
        cov = np.linalg.pinv(result.jac.T @ result.jac) * sigma2
        std_err = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except (np.linalg.LinAlgError, ValueError):
        std_err = np.full(n_par, np.nan)
    params = {}
    for name, value, error in zip(names, result.x, std_err):
        relative = abs(error / value) * 100.0 if value != 0 else float("nan")
        params[name] = {
            "value": float(value),
            "std_error": float(error),
            "relative_error_pct": float(relative),
        }
    return {
        "parameters": params,
        "success": bool(result.success),
        "message": str(result.message),
        "cost": float(result.cost),
        "residual_rmse": float(math.sqrt(float(np.mean(result.fun ** 2)))),
    }


def fit_si(obs):
    """Fit beta_eff = beta*r of the SI model to cumulative confirmed cases."""
    population, days = obs["N"], obs["days"]
    c0 = max(float(obs["cumulative"][0]), 1.0)
    scale = max(1.0, float(np.max(obs["cumulative"])))

    def residual(p):
        path = simulate_si(p[0], population, c0, days)
        return (population - path[:, 0] - obs["cumulative"]) / scale

    fit = _least_squares_fit(residual, [0.2], [1e-6], [10.0], ["beta_eff"])
    path = simulate_si(fit["parameters"]["beta_eff"]["value"], population, c0, days)
    fit["predicted_confirmed"] = population - path[:, 0]
    fit["predicted_infectious"] = population - path[:, 0]
    fit["predicted_removed"] = np.zeros(days + 1)
    return fit


def fit_sir(obs):
    """Fit beta and gamma of the SIR model to active infectious and removed series."""
    population, days = obs["N"], obs["days"]
    i0 = max(float(obs["infectious"][0]), 1.0)
    r0 = max(float(obs["removed"][0]), 0.0)
    scale_i = max(1.0, float(np.max(obs["infectious"])))
    scale_r = max(1.0, float(np.max(obs["removed"])))

    def residual(p):
        path = simulate_sir(p[0], p[1], population, i0, r0, days)
        return np.concatenate((
            (path[:, 1] - obs["infectious"]) / scale_i,
            (path[:, 2] - obs["removed"]) / scale_r,
        ))

    fit = _least_squares_fit(
        residual, [0.2, 0.05], [1e-6, 1e-6], [10.0, 5.0], ["beta", "gamma"]
    )
    beta = fit["parameters"]["beta"]["value"]
    gamma = fit["parameters"]["gamma"]["value"]
    fit["R0"] = beta / gamma if gamma > 0 else math.inf
    path = simulate_sir(beta, gamma, population, i0, r0, days)
    fit["predicted_confirmed"] = path[:, 1] + path[:, 2]
    fit["predicted_infectious"] = path[:, 1]
    fit["predicted_removed"] = path[:, 2]
    return fit


def fit_seir(obs):
    """Fit beta_eff = beta*r, sigma and gamma of the SEIR model."""
    population, days = obs["N"], obs["days"]
    e0 = max(float(obs["exposed"][0]), 0.0)
    i0 = max(float(obs["infectious"][0]), 1.0)
    r0 = max(float(obs["removed"][0]), 0.0)
    scale_i = max(1.0, float(np.max(obs["infectious"])))
    scale_r = max(1.0, float(np.max(obs["removed"])))

    def residual(p):
        path = simulate_seir(p[0], p[1], p[2], population, e0, i0, r0, days)
        return np.concatenate((
            (path[:, 2] - obs["infectious"]) / scale_i,
            (path[:, 3] - obs["removed"]) / scale_r,
        ))

    fit = _least_squares_fit(
        residual, [0.2, 0.2, 0.05], [1e-6, 1e-3, 1e-6], [10.0, 5.0, 5.0],
        ["beta_eff", "sigma", "gamma"],
    )
    beta = fit["parameters"]["beta_eff"]["value"]
    sigma = fit["parameters"]["sigma"]["value"]
    gamma = fit["parameters"]["gamma"]["value"]
    fit["R0"] = beta / gamma if gamma > 0 else math.inf
    path = simulate_seir(beta, sigma, gamma, population, e0, i0, r0, days)
    fit["predicted_confirmed"] = path[:, 2] + path[:, 3]
    fit["predicted_infectious"] = path[:, 2]
    fit["predicted_removed"] = path[:, 3]
    return fit


def estimate_all(observed):
    """Fit SI, SIR and SEIR models. Returns {model_name: fit_dict}."""
    return {
        "SI": fit_si(observed),
        "SIR": fit_sir(observed),
        "SEIR": fit_seir(observed),
    }


def write_parameter_estimates(estimates, path, population):
    """Write fitted values, standard errors and relative errors to a text file."""
    lines = [
        "Parameter estimation results (least squares fit to Hubei COVID-19 data)",
        f"Population N = {population}",
        "",
    ]
    for name, fit in estimates.items():
        lines.append(
            f"Model: {name}  success={fit['success']}  "
            f"scaled residual RMSE={fit['residual_rmse']:.6g}"
        )
        for pname, info in fit["parameters"].items():
            lines.append(
                f"  {pname}: value={info['value']:.6g}, std_error={info['std_error']:.6g}, "
                f"relative_error={info['relative_error_pct']:.2f}%"
            )
        if "R0" in fit:
            lines.append(f"  R0 = {fit['R0']:.4f}")
        lines.append("")
    from data_management import write_text  # local import avoids cycles
    return write_text(lines, path)
