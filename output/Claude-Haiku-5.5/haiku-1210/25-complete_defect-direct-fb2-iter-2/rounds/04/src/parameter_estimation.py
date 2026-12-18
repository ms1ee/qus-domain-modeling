"""Parameter estimation for SI, SIR and SEIR models fitted to observed data."""

from __future__ import annotations

import logging

import numpy as np
from scipy.optimize import least_squares

from file_utils import write_text
from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from models.si_model import SIModel
from validation import check_positive

LOGGER = logging.getLogger(__name__)

_LOWER = 1e-6
_UPPER = 5.0


def _as_series(values, name: str) -> np.ndarray:
    array = np.asarray(values, dtype=float).ravel()
    if array.size < 3:
        raise ValueError(f"{name} needs at least 3 observations")
    if not np.all(np.isfinite(array)):
        raise ValueError(f"{name} contains non-finite values")
    return array


def _series_scale(*arrays) -> float:
    scale = max(float(np.max(np.abs(a))) for a in arrays)
    return scale if scale > 0 else 1.0


def _error_metrics(simulated, observed) -> tuple[float, float]:
    diff = np.asarray(simulated, dtype=float) - np.asarray(observed, dtype=float)
    return float(np.sqrt(np.mean(diff ** 2))), float(np.mean(np.abs(diff)))


def _fit(residual_fn, starts, lower, upper):
    """Multi-start bounded least squares; returns the best scipy result."""
    best = None
    for start in starts:
        x0 = np.clip(np.asarray(start, dtype=float), lower + 1e-9, upper - 1e-9)
        try:
            result = least_squares(residual_fn, x0, bounds=(lower, upper), max_nfev=500)
        except (ValueError, ArithmeticError) as exc:
            LOGGER.debug("start %s failed: %s", start, exc)
            continue
        if best is None or result.cost < best.cost:
            best = result
    if best is None or not np.isfinite(best.cost):
        raise RuntimeError("parameter estimation failed for every starting point")
    return best


def _standard_errors(result, n_obs: int) -> np.ndarray:
    """Approximate standard errors from the Jacobian at the optimum."""
    jac = np.asarray(result.jac, dtype=float)
    dof = max(n_obs - jac.shape[1], 1)
    sigma2 = 2.0 * float(result.cost) / dof
    covariance = np.linalg.pinv(jac.T @ jac) * sigma2
    return np.sqrt(np.clip(np.diag(covariance), 0.0, None))


def _build_result(model, names, result, pairs, population, initial, days) -> dict:
    """Assemble the fit dictionary with parameters, errors and metrics."""
    n_obs = sum(obs.size for _, obs in pairs.values())
    values = np.asarray(result.x, dtype=float)
    errors = _standard_errors(result, n_obs)
    metrics = {}
    for variable, (simulated, observed) in pairs.items():
        rmse, mae = _error_metrics(simulated, observed)
        metrics[f"rmse_{variable}"] = rmse
        metrics[f"mae_{variable}"] = mae
    return {
        "model": model,
        "parameters": {name: float(v) for name, v in zip(names, values)},
        "std_errors": {name: float(e) for name, e in zip(names, errors)},
        "metrics": metrics,
        "cost": float(result.cost),
        "success": bool(result.success),
        "message": str(result.message),
        "population": float(population),
        "initial": {k: float(v) for k, v in initial.items()},
        "days": int(days),
        "n_days": int(days) + 1,
        "n_observations": int(n_obs),
    }


def fit_si(observed_I, population: float, S0: float, I0: float) -> dict:
    """Fit the effective contact rate beta*r of the SI model to observed infectious counts."""
    obs_I = _as_series(observed_I, "observed_I")
    population = check_positive("population", population)
    days = obs_I.size - 1
    scale = _series_scale(obs_I)

    def simulate(params):
        return SIModel(
            {
                "N": population,
                "beta": float(params[0]),
                "r": 1.0,
                "S0": S0,
                "I0": I0,
                "days": days,
                "dt": 1.0,
            }
        ).run_simulation()

    def residuals(params):
        return (simulate(params)["I"] - obs_I) / scale

    result = _fit(
        residuals,
        starts=[[0.05], [0.2], [1.0]],
        lower=np.array([_LOWER]),
        upper=np.array([_UPPER]),
    )
    sim = simulate(result.x)
    return _build_result(
        "SI",
        ["beta_r"],
        result,
        {"I": (sim["I"], obs_I)},
        population,
        {"S0": S0, "I0": I0},
        days,
    )


def fit_sir(observed_I, observed_R, population: float, S0: float, I0: float, R0: float) -> dict:
    """Fit beta and gamma of the SIR model to observed infectious and removed counts."""
    obs_I = _as_series(observed_I, "observed_I")
    obs_R = _as_series(observed_R, "observed_R")
    if obs_I.size != obs_R.size:
        raise ValueError("observed_I and observed_R must have the same length")
    population = check_positive("population", population)
    days = obs_I.size - 1
    scale = _series_scale(obs_I, obs_R)

    def simulate(params):
        return SIRModel(
            {
                "N": population,
                "beta": float(params[0]),
                "gamma": float(params[1]),
                "S0": S0,
                "I0": I0,
                "R0": R0,
                "days": days,
                "dt": 1.0,
            }
        ).run_simulation()

    def residuals(params):
        sim = simulate(params)
        return np.concatenate(((sim["I"] - obs_I) / scale, (sim["R"] - obs_R) / scale))

    result = _fit(
        residuals,
        starts=[[0.1, 0.05], [0.3, 0.1], [0.05, 0.1], [1.0, 0.5], [0.5, 0.2]],
        lower=np.array([_LOWER, _LOWER]),
        upper=np.array([_UPPER, _UPPER]),
    )
    sim = simulate(result.x)
    return _build_result(
        "SIR",
        ["beta", "gamma"],
        result,
        {"I": (sim["I"], obs_I), "R": (sim["R"], obs_R)},
        population,
        {"S0": S0, "I0": I0, "R0": R0},
        days,
    )


def fit_seir(
    observed_I, observed_R, population: float, S0: float, E0: float, I0: float, R0: float
) -> dict:
    """Fit beta, sigma and gamma of the SEIR model (exposed counts are unobserved)."""
    obs_I = _as_series(observed_I, "observed_I")
    obs_R = _as_series(observed_R, "observed_R")
    if obs_I.size != obs_R.size:
        raise ValueError("observed_I and observed_R must have the same length")
    population = check_positive("population", population)
    days = obs_I.size - 1
    scale = _series_scale(obs_I, obs_R)

    def simulate(params):
        return SEIRModel(
            {
                "N": population,
                "beta": float(params[0]),
                "sigma": float(params[1]),
                "gamma": float(params[2]),
                "S0": S0,
                "E0": E0,
                "I0": I0,
                "R0": R0,
                "days": days,
                "dt": 1.0,
            }
        ).run_simulation()

    def residuals(params):
        sim = simulate(params)
        return np.concatenate(((sim["I"] - obs_I) / scale, (sim["R"] - obs_R) / scale))

    result = _fit(
        residuals,
        starts=[[0.3, 0.2, 0.1], [0.1, 0.1, 0.1], [0.5, 0.3, 0.2], [1.0, 0.5, 0.3]],
        lower=np.array([_LOWER, _LOWER, _LOWER]),
        upper=np.array([_UPPER, _UPPER, _UPPER]),
    )
    sim = simulate(result.x)
    return _build_result(
        "SEIR",
        ["beta", "sigma", "gamma"],
        result,
        {"I": (sim["I"], obs_I), "R": (sim["R"], obs_R)},
        population,
        {"S0": S0, "E0": E0, "I0": I0, "R0": R0},
        days,
    )


def predict_with_fit(fit: dict, days: int | None = None) -> dict:
    """Simulate a fitted model over ``days`` (default: the fit's own window)."""
    if "error" in fit:
        raise ValueError(f"cannot predict with a failed fit: {fit['error']}")
    days = fit["days"] if days is None else int(days)
    name = fit["model"]
    params = fit["parameters"]
    init = fit["initial"]
    population = fit["population"]
    if name == "SI":
        return SIModel(
            {
                "N": population,
                "beta": params["beta_r"],
                "r": 1.0,
                "S0": init["S0"],
                "I0": init["I0"],
                "days": days,
                "dt": 1.0,
            }
        ).run_simulation()
    if name == "SIR":
        return SIRModel(
            {
                "N": population,
                "beta": params["beta"],
                "gamma": params["gamma"],
                "S0": init["S0"],
                "I0": init["I0"],
                "R0": init["R0"],
                "days": days,
                "dt": 1.0,
            }
        ).run_simulation()
    if name == "SEIR":
        return SEIRModel(
            {
                "N": population,
                "beta": params["beta"],
                "sigma": params["sigma"],
                "gamma": params["gamma"],
                "S0": init["S0"],
                "E0": init["E0"],
                "I0": init["I0"],
                "R0": init["R0"],
                "days": days,
                "dt": 1.0,
            }
        ).run_simulation()
    raise ValueError(f"unknown model {name!r}")


def write_estimation_report(fits: dict, path) -> None:
    """Write parameter values, standard errors, fit metrics and derived quantities."""
    lines = [
        "Parameter estimation results",
        "Data: Hubei Province COVID-19 daily compartments (data/epidemic_data.xlsx)",
        "Standard errors are asymptotic approximations from the Jacobian at the optimum.",
        "",
    ]
    for name in ("SI", "SIR", "SEIR"):
        fit = fits.get(name)
        lines.append(f"Model: {name}")
        if fit is None or "error" in fit:
            reason = "not run" if fit is None else fit["error"]
            lines.append(f"  status: failed ({reason})")
            lines.append("")
            continue
        lines.append(f"  population N: {fit['population']:.0f}")
        lines.append(f"  observation days: {fit['n_days']}")
        for pname, value in fit["parameters"].items():
            error = fit["std_errors"][pname]
            lines.append(f"  {pname} = {value:.6f} +/- {error:.6f}")
        params = fit["parameters"]
        if "beta" in params and "gamma" in params:
            r0 = params["beta"] / params["gamma"]
            lines.append(f"  R0 = beta/gamma = {r0:.4f}")
        if "sigma" in params:
            lines.append(f"  mean incubation period 1/sigma = {1.0 / params['sigma']:.3f} days")
        if "gamma" in params:
            lines.append(f"  mean infectious period 1/gamma = {1.0 / params['gamma']:.3f} days")
        for key, value in fit["metrics"].items():
            lines.append(f"  {key} = {value:.4f}")
        lines.append(f"  converged = {fit['success']} ({fit['message']})")
        lines.append("")
    write_text(path, "\n".join(lines))


def estimate_all_models(series: dict, population: float, output_path=None) -> dict:
    """Fit SI, SIR and SEIR to the full observed record and optionally write the report."""
    S = np.asarray(series["S"], dtype=float)
    E = np.asarray(series["E"], dtype=float)
    I = np.asarray(series["I"], dtype=float)
    R = np.asarray(series["R"], dtype=float)
    fits = {}
    runners = {
        "SI": lambda: fit_si(I, population, S[0], I[0]),
        "SIR": lambda: fit_sir(I, R, population, S[0], I[0], R[0]),
        "SEIR": lambda: fit_seir(I, R, population, S[0], E[0], I[0], R[0]),
    }
    for name, runner in runners.items():
        try:
            fits[name] = runner()
        except (ValueError, RuntimeError) as exc:
            LOGGER.error("parameter estimation for %s failed: %s", name, exc)
            fits[name] = {"model": name, "error": str(exc)}
    if output_path is not None:
        write_estimation_report(fits, output_path)
    return fits
