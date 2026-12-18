"""Parameter estimation for the SI, SIR and SEIR models fitted to observed data."""

import logging

import numpy as np
from scipy.optimize import least_squares

from config import get_parameters
from models.si_model import SIModel
from models.seir_model import SEIRModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

PENALTY = 1e6
FIT_DT = 0.1  # sub-daily step keeps RK4 stable during the optimisation


def _observations(df):
    """Extract the observed compartments as float arrays."""
    return {key: df[key].to_numpy(dtype=float) for key in ("S", "E", "I", "R")}


def error_metrics(observed, predicted):
    """Return MSE, RMSE and MAE between two equally long arrays."""
    observed = np.asarray(observed, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    diff = predicted - observed
    mse = float(np.mean(diff ** 2))
    return {
        "MSE": mse,
        "RMSE": float(np.sqrt(mse)),
        "MAE": float(np.mean(np.abs(diff))),
    }


def _standard_errors(result):
    """Asymptotic standard errors from the Jacobian at the solution."""
    jac = np.asarray(result.jac, dtype=float)
    n_obs, n_par = jac.shape
    dof = max(n_obs - n_par, 1)
    scale = 2.0 * result.cost / dof
    try:
        cov = np.linalg.inv(jac.T @ jac) * scale
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        return np.full(n_par, np.nan)


def _multistart_fit(residual, starts, lower, upper, names):
    """Run bounded least squares from several starting points and keep the best."""
    best = None
    for x0 in starts:
        try:
            result = least_squares(
                residual, x0, bounds=(lower, upper), x_scale="jac", max_nfev=2000,
            )
        except (ValueError, FloatingPointError, np.linalg.LinAlgError) as exc:
            logger.warning("fit from start %s failed: %s", x0, exc)
            continue
        if not np.isfinite(result.cost):
            continue
        if best is None or result.cost < best.cost:
            best = result
    if best is None:
        raise RuntimeError("parameter estimation failed for every starting point")
    errors = _standard_errors(best)
    params = {
        name: (float(value), float(error))
        for name, value, error in zip(names, best.x, errors)
    }
    return params, best


def fit_si(df, population, contact_rate):
    """Estimate beta of the SI model (contact rate r fixed) by fitting active infections."""
    obs = _observations(df)
    days = len(df) - 1
    i0 = float(obs["I"][0])
    base = get_parameters("si", {
        "N": population, "S0": population - i0, "I0": i0,
        "r": contact_rate, "days": days, "dt": FIT_DT,
    })

    def residual(p):
        try:
            sim = SIModel(dict(base, beta=p[0])).run_simulation()
        except ValueError:
            return np.full(days, PENALTY)
        return sim["I"][1:] - obs["I"][1:]

    params, _ = _multistart_fit(
        residual, [[1e-4], [1e-3], [1e-2]], [1e-7], [1.0], ["beta"],
    )
    config = dict(base, beta=params["beta"][0])
    sim = SIModel(config).run_simulation()
    return {
        "name": "SI",
        "config": config,
        "params": params,
        "derived": {},
        "metrics": {"I": error_metrics(obs["I"][1:], sim["I"][1:])},
    }


def fit_sir(df, population):
    """Estimate beta and gamma of the SIR model by fitting I and R."""
    obs = _observations(df)
    days = len(df) - 1
    i0, r0 = float(obs["I"][0]), float(obs["R"][0])
    base = get_parameters("sir", {
        "N": population, "S0": population - i0 - r0, "I0": i0, "R0": r0,
        "days": days, "dt": FIT_DT,
    })

    def residual(p):
        try:
            sim = SIRModel(dict(base, beta=p[0], gamma=p[1])).run_simulation()
        except ValueError:
            return np.full(2 * days, PENALTY)
        return np.concatenate([
            sim["I"][1:] - obs["I"][1:],
            sim["R"][1:] - obs["R"][1:],
        ])

    params, _ = _multistart_fit(
        residual,
        [[0.05, 0.1], [0.2, 0.1], [0.5, 0.2]],
        [1e-6, 1e-6], [5.0, 5.0],
        ["beta", "gamma"],
    )
    config = dict(base, beta=params["beta"][0], gamma=params["gamma"][0])
    sim = SIRModel(config).run_simulation()
    return {
        "name": "SIR",
        "config": config,
        "params": params,
        "derived": {"basic_reproduction_number": config["beta"] / config["gamma"]},
        "metrics": {
            "I": error_metrics(obs["I"][1:], sim["I"][1:]),
            "R": error_metrics(obs["R"][1:], sim["R"][1:]),
        },
    }


def fit_seir(df, population, contact_rate):
    """Estimate beta, sigma and gamma of the SEIR model (r fixed) by fitting I and R."""
    obs = _observations(df)
    days = len(df) - 1
    e0, i0, r0 = float(obs["E"][0]), float(obs["I"][0]), float(obs["R"][0])
    base = get_parameters("seir", {
        "N": population, "S0": population - e0 - i0 - r0,
        "E0": e0, "I0": i0, "R0": r0, "r": contact_rate,
        "days": days, "dt": FIT_DT,
    })

    def residual(p):
        try:
            sim = SEIRModel(dict(base, beta=p[0], sigma=p[1], gamma=p[2])).run_simulation()
        except ValueError:
            return np.full(2 * days, PENALTY)
        return np.concatenate([
            sim["I"][1:] - obs["I"][1:],
            sim["R"][1:] - obs["R"][1:],
        ])

    params, _ = _multistart_fit(
        residual,
        [[0.05, 0.1, 0.1], [0.2, 0.2, 0.1], [0.5, 0.3, 0.2]],
        [1e-6, 1e-3, 1e-3], [1.0, 5.0, 5.0],
        ["beta", "sigma", "gamma"],
    )
    config = dict(base, beta=params["beta"][0], sigma=params["sigma"][0], gamma=params["gamma"][0])
    sim = SEIRModel(config).run_simulation()
    return {
        "name": "SEIR",
        "config": config,
        "params": params,
        "derived": {"R0_basic": sim["R0_basic"]},
        "metrics": {
            "I": error_metrics(obs["I"][1:], sim["I"][1:]),
            "R": error_metrics(obs["R"][1:], sim["R"][1:]),
        },
    }


def estimate_all(df, population, si_contact_rate=10.0, seir_contact_rate=20.0):
    """Fit every model; failures are logged and the model is skipped."""
    fits = {}
    attempts = (
        ("SI", lambda: fit_si(df, population, si_contact_rate)),
        ("SIR", lambda: fit_sir(df, population)),
        ("SEIR", lambda: fit_seir(df, population, seir_contact_rate)),
    )
    for name, func in attempts:
        try:
            fits[name] = func()
            logger.info("parameter estimation finished for %s", name)
        except (RuntimeError, ValueError) as exc:
            logger.error("parameter estimation failed for %s: %s", name, exc)
    return fits


def estimation_lines(fits):
    """Human-readable lines describing the fitted parameters and errors."""
    lines = []
    for name, fit in fits.items():
        lines.append(f"[{name}]")
        for param, (value, error) in fit["params"].items():
            lines.append(f"  {param} = {value:.6f} +/- {error:.6f} (standard error)")
        for key, value in fit["derived"].items():
            lines.append(f"  {key} = {value:.4f}")
        for var, metrics in fit["metrics"].items():
            lines.append(
                f"  fit to {var}: MSE={metrics['MSE']:.4f}, "
                f"RMSE={metrics['RMSE']:.4f}, MAE={metrics['MAE']:.4f}"
            )
        lines.append("")
    return lines


def write_estimation_report(fits, path):
    """Write output/results/parameter_estimation.txt."""
    from pathlib import Path

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    header = [
        "Parameter estimation results",
        "Method: multi-start bounded least squares (scipy.optimize.least_squares)",
        "Errors: asymptotic standard errors from the Jacobian at the optimum",
        "",
    ]
    if not fits:
        header.append("No model could be fitted.")
    path.write_text("\n".join(header + estimation_lines(fits)), encoding="utf-8")
    return path
