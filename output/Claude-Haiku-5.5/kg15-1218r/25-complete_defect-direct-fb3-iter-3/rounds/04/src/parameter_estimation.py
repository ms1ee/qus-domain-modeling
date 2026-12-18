"""Parameter estimation for SI, SIR and SEIR models fitted to observed data.

Fitting uses scipy.optimize.least_squares on the observed I and R series (SI fits I only)
with the residuals normalised by the magnitude of each series. Several starting points
are tried and the best fit is kept. Standard errors come from the Gauss-Newton
approximation of the covariance matrix.
"""

import logging

import numpy as np
from scipy.optimize import least_squares

from models.ode_utils import integrate_daily

LOGGER = logging.getLogger(__name__)

FIT_DT = 0.1
SI_STARTS = ([0.05], [0.2], [0.6])
SIR_STARTS = ([0.2, 0.05], [0.5, 0.1], [1.0, 0.3], [0.3, 0.2])
SEIR_STARTS = ([0.5, 0.2, 0.1], [1.0, 0.3, 0.2], [0.3, 0.1, 0.05])


def _fit_model(names, starts, lower, upper, simulate, observed):
    """Least-squares fit of ``simulate(params)`` to the observed dict of series."""
    keys = list(observed)
    scales = {key: max(float(np.max(np.abs(observed[key]))), 1.0) for key in keys}

    def residuals(params):
        predicted = simulate(params)
        return np.concatenate([(predicted[key] - observed[key]) / scales[key] for key in keys])

    best = None
    for start in starts:
        try:
            sol = least_squares(
                residuals,
                np.asarray(start, dtype=float),
                bounds=(np.asarray(lower, float), np.asarray(upper, float)),
            )
        except (ValueError, RuntimeError, FloatingPointError) as exc:
            LOGGER.warning("fit from start %s failed: %s", start, exc)
            continue
        if best is None or sol.cost < best.cost:
            best = sol
    if best is None:
        raise RuntimeError("parameter fitting failed for every starting point")

    predicted = simulate(best.x)
    n_residuals = best.fun.size
    dof = max(n_residuals - len(names), 1)
    sigma2 = 2.0 * best.cost / dof
    try:
        covariance = np.linalg.pinv(best.jac.T @ best.jac) * sigma2
        std_errors = np.sqrt(np.clip(np.diag(covariance), 0.0, None))
    except np.linalg.LinAlgError:
        std_errors = np.full(len(names), np.nan)

    mse = {k: float(np.mean((predicted[k] - observed[k]) ** 2)) for k in keys}
    mae = {k: float(np.mean(np.abs(predicted[k] - observed[k]))) for k in keys}
    return {
        "parameters": {name: float(v) for name, v in zip(names, best.x)},
        "std_errors": {name: float(v) for name, v in zip(names, std_errors)},
        "mse": mse,
        "mae": mae,
        "rmse": {k: float(np.sqrt(mse[k])) for k in keys},
        "predicted": {k: np.asarray(predicted[k], dtype=float) for k in keys},
        "observed": {k: np.asarray(observed[k], dtype=float) for k in keys},
        "converged": bool(best.success),
    }


def fit_si(observed_i, population, init):
    """Fit the SI contact-rate parameter k in dI/dt = k*S*I/N to observed infectious counts."""
    days = len(observed_i) - 1

    def simulate(params):
        rate = params[0]

        def rhs(y):
            flow = rate * y[0] * y[1] / population
            return np.array([-flow, flow])

        traj = integrate_daily(rhs, [init["S"], init["I"]], days, FIT_DT)
        return {"I": traj[:, 1]}

    return _fit_model(
        ["k"], SI_STARTS, [0.0], [50.0], simulate, {"I": np.asarray(observed_i, float)}
    )


def fit_sir(observed_i, observed_r, population, init):
    """Fit beta and gamma of the SIR model to observed I and R."""
    days = len(observed_i) - 1

    def simulate(params):
        beta, gamma = params

        def rhs(y):
            s, i, _ = y
            new_infections = beta * s * i / population
            return np.array([-new_infections, new_infections - gamma * i, gamma * i])

        traj = integrate_daily(rhs, [init["S"], init["I"], init["R"]], days, FIT_DT)
        return {"I": traj[:, 1], "R": traj[:, 2]}

    observed = {"I": np.asarray(observed_i, float), "R": np.asarray(observed_r, float)}
    result = _fit_model(["beta", "gamma"], SIR_STARTS, [0.0, 0.0], [20.0, 5.0],
                        simulate, observed)
    beta = result["parameters"]["beta"]
    gamma = result["parameters"]["gamma"]
    result["basic_reproduction_number"] = beta / gamma if gamma > 0 else float("nan")
    return result


def fit_seir(observed_i, observed_r, population, init):
    """Fit beta, sigma and gamma of the SEIR model to observed I and R."""
    days = len(observed_i) - 1

    def simulate(params):
        beta, sigma, gamma = params

        def rhs(y):
            s, e, i, _ = y
            new_exposed = beta * s * i / population
            return np.array([
                -new_exposed,
                new_exposed - sigma * e,
                sigma * e - gamma * i,
                gamma * i,
            ])

        traj = integrate_daily(
            rhs, [init["S"], init["E"], init["I"], init["R"]], days, FIT_DT
        )
        return {"I": traj[:, 2], "R": traj[:, 3]}

    observed = {"I": np.asarray(observed_i, float), "R": np.asarray(observed_r, float)}
    result = _fit_model(
        ["beta", "sigma", "gamma"], SEIR_STARTS, [0.0, 0.0, 0.0], [20.0, 5.0, 5.0],
        simulate, observed,
    )
    beta = result["parameters"]["beta"]
    gamma = result["parameters"]["gamma"]
    result["basic_reproduction_number"] = beta / gamma if gamma > 0 else float("nan")
    return result


def estimate_parameters(observed, population):
    """Fit SI, SIR and SEIR models. ``observed`` holds arrays S, E, I, R (one value per day)."""
    s_arr = np.asarray(observed["S"], dtype=float)
    e_arr = np.asarray(observed["E"], dtype=float)
    i_arr = np.asarray(observed["I"], dtype=float)
    r_arr = np.asarray(observed["R"], dtype=float)
    if len(i_arr) < 3:
        raise ValueError("at least three days of observations are required")
    population = float(population)
    init = {"S": s_arr[0], "E": e_arr[0], "I": i_arr[0], "R": r_arr[0]}
    return {
        "SI": fit_si(i_arr, population, init),
        "SIR": fit_sir(i_arr, r_arr, population, init),
        "SEIR": fit_seir(i_arr, r_arr, population, init),
        "population": population,
        "n_days": int(len(i_arr)),
    }


def format_estimation_lines(estimates):
    """Human-readable lines describing the fitted parameters and errors."""
    lines = [
        f"Population N = {estimates['population']:.0f}",
        f"Observation window = {estimates['n_days']} days",
        "",
    ]
    for name in ("SI", "SIR", "SEIR"):
        est = estimates[name]
        lines.append(f"[{name}]")
        for param, value in est["parameters"].items():
            lines.append(f"  {param} = {value:.6g} +/- {est['std_errors'][param]:.3g}")
        if "basic_reproduction_number" in est:
            lines.append(
                f"  basic reproduction number R0 = beta/gamma = "
                f"{est['basic_reproduction_number']:.4f}"
            )
        for key in est["rmse"]:
            lines.append(
                f"  {key}: RMSE = {est['rmse'][key]:.6g}, MAE = {est['mae'][key]:.6g}"
            )
        lines.append(f"  converged = {est['converged']}")
        lines.append("")
    return lines


def write_estimation_report(estimates, path):
    """Write parameter_estimation.txt and return the lines written."""
    lines = ["Parameter estimation results (Hubei Province COVID-19 data)", ""]
    lines.extend(format_estimation_lines(estimates))
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return lines
