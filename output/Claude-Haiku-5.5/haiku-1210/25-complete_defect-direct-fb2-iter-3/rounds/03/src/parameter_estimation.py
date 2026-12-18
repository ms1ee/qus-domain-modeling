"""Parameter estimation for the SIR and SEIR models using observed data."""

import logging
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares

from model_evaluation import compute_error_metrics
from models.seir_model import SEIRModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)


def _fit(residual, starts, lower, upper, names):
    """Run bounded least squares from several starts and return the best fit.

    The returned dict holds parameter values, asymptotic standard errors
    (from the Jacobian at the solution), the cost and convergence flag.
    """
    best = None
    for x0 in starts:
        try:
            result = least_squares(residual, x0, bounds=(lower, upper),
                                   x_scale="jac", method="trf")
        except (ValueError, np.linalg.LinAlgError) as exc:
            logger.warning("start %s failed: %s", x0, exc)
            continue
        if not np.all(np.isfinite(result.fun)):
            continue
        if best is None or result.cost < best.cost:
            best = result
    if best is None:
        raise RuntimeError("parameter estimation failed for every start")
    n_params = best.x.size
    n_obs = best.fun.size
    sigma2 = 2.0 * best.cost / max(n_obs - n_params, 1)
    try:
        cov = np.linalg.pinv(best.jac.T @ best.jac) * sigma2
        std_errors = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        std_errors = np.full(n_params, np.nan)
    return {
        "names": list(names),
        "values": best.x.copy(),
        "std_errors": std_errors,
        "cost": float(best.cost),
        "success": bool(best.success),
        "n_obs": int(n_obs),
    }


def _as_series(name, values):
    arr = np.asarray(values, dtype=float)
    if arr.ndim != 1 or arr.size < 2:
        raise ValueError(f"{name} must be a 1-D series with at least 2 points")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contains non-finite values")
    return arr


def estimate_sir(I_obs, R_obs, N, dt=0.1):
    """Fit beta and gamma of the SIR model to observed I and R series.

    Initial conditions are taken from day 0 of the observations.
    """
    I_obs = _as_series("I_obs", I_obs)
    R_obs = _as_series("R_obs", R_obs)
    if I_obs.size != R_obs.size:
        raise ValueError("I_obs and R_obs must have equal length")
    days = I_obs.size - 1
    I0 = float(I_obs[0])
    R0 = float(R_obs[0])
    scale = max(float(np.max(I_obs)), float(np.max(R_obs)), 1.0)

    def simulate(params):
        model = SIRModel({"N": N, "beta": params[0], "gamma": params[1],
                          "I0": I0, "R0": R0, "days": days, "dt": dt})
        return model.run_simulation()

    def residual(params):
        out = simulate(params)
        return np.concatenate([out["I"] - I_obs,
                               out["R"] - R_obs]) / scale

    starts = [np.array([b, g]) for b in (0.1, 0.3, 0.6)
              for g in (0.05, 0.1, 0.3)]
    fit = _fit(residual, starts, [1e-6, 1e-6], [5.0, 5.0],
               ["beta", "gamma"])
    beta, gamma = fit["values"]
    out = simulate(fit["values"])
    fit["R0"] = float(beta / gamma)
    fit["fit"] = {"I": out["I"], "R": out["R"]}
    fit["metrics"] = {"I": compute_error_metrics(I_obs, out["I"]),
                      "R": compute_error_metrics(R_obs, out["R"])}
    return fit


def estimate_seir(I_obs, R_obs, E_obs, N, dt=0.1):
    """Fit beta, sigma and gamma of the SEIR model to observed series.

    The exposed initial condition is taken from ``E_obs[0]``.
    """
    I_obs = _as_series("I_obs", I_obs)
    R_obs = _as_series("R_obs", R_obs)
    E_obs = _as_series("E_obs", E_obs)
    if not (I_obs.size == R_obs.size == E_obs.size):
        raise ValueError("observed series must have equal length")
    days = I_obs.size - 1
    E0 = float(E_obs[0])
    I0 = float(I_obs[0])
    R0 = float(R_obs[0])
    scale = max(float(np.max(I_obs)), float(np.max(R_obs)), 1.0)

    def simulate(params):
        model = SEIRModel({"N": N, "beta": params[0], "sigma": params[1],
                           "gamma": params[2], "E0": E0, "I0": I0,
                           "R0": R0, "days": days, "dt": dt})
        return model.run_simulation()

    def residual(params):
        out = simulate(params)
        return np.concatenate([out["I"] - I_obs,
                               out["R"] - R_obs]) / scale

    starts = [np.array([b, s, g]) for b in (0.2, 0.5)
              for s in (0.1, 0.3) for g in (0.05, 0.2)]
    fit = _fit(residual, starts, [1e-6, 1e-6, 1e-6], [5.0, 5.0, 5.0],
               ["beta", "sigma", "gamma"])
    beta, sigma, gamma = fit["values"]
    out = simulate(fit["values"])
    fit["R0"] = float(beta / gamma)
    fit["fit"] = {"E": out["E"], "I": out["I"], "R": out["R"]}
    fit["metrics"] = {"I": compute_error_metrics(I_obs, out["I"]),
                      "R": compute_error_metrics(R_obs, out["R"])}
    return fit


def write_parameter_estimation(results, path):
    """Write fitted values, standard errors and fit metrics to a text file."""
    lines = ["Parameter estimation results (Hubei Province COVID-19 data)", ""]
    for name, fit in results.items():
        lines.append(f"Model: {name}")
        for pname, value, error in zip(fit["names"], fit["values"],
                                       fit["std_errors"]):
            rel = abs(error / value) * 100.0 if value else float("nan")
            lines.append(f"  {pname:<8} = {value:.6g}  (std error "
                         f"{error:.3g}, relative error {rel:.2f}%)")
        lines.append(f"  R0 (beta/gamma) = {fit['R0']:.4f}")
        lines.append(f"  observations = {fit['n_obs']}, least-squares cost = "
                     f"{fit['cost']:.6g}, converged = {fit['success']}")
        for component, metrics in fit["metrics"].items():
            lines.append(f"  fit to {component}: MSE = "
                         f"{metrics['MSE']:.6g}, MAE = {metrics['MAE']:.6g}")
        lines.append("")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
