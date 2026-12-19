"""Parameter estimation for the SI, SIR and SEIR models from observed data.

Fitting uses bounded trust-region least squares (scipy.optimize.least_squares).
Standard errors come from the Jacobian at the solution.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares

from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

# Sub-step size used inside the fitting simulations (keeps RK4 stable).
ESTIMATION_DT = 0.1


@dataclass
class ParameterEstimate:
    """A fitted parameter with its standard error."""

    parameter_name: str
    fitted_value: float
    error: float  # standard error from the Jacobian


@dataclass
class EstimationResult:
    """Result of fitting one model to the observed data."""

    method: str
    output_file: str
    estimates: list[ParameterEstimate] = field(default_factory=list)
    rmse: float = float("nan")
    predicted_cumulative: np.ndarray | None = None
    converged: bool = False
    message: str = ""
    derived: dict = field(default_factory=dict)


def _fit(residual, x0, lower, upper, scale: float):
    """Run a bounded least-squares fit.

    Returns (parameters, standard errors, RMSE in original units, converged, message).
    """
    x0 = np.asarray(x0, dtype=float)
    lower = np.asarray(lower, dtype=float)
    upper = np.asarray(upper, dtype=float)
    nan_params = np.full(x0.size, np.nan)
    try:
        sol = least_squares(residual, x0, bounds=(lower, upper), method="trf")
    except (ValueError, FloatingPointError, np.linalg.LinAlgError) as exc:
        logger.error("least-squares fit failed: %s", exc)
        return nan_params, nan_params.copy(), float("nan"), False, str(exc)

    n_obs, n_par = sol.fun.size, sol.x.size
    dof = max(n_obs - n_par, 1)
    s2 = 2.0 * sol.cost / dof
    try:
        cov = np.linalg.pinv(sol.jac.T @ sol.jac) * s2
        std_err = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        std_err = np.full(n_par, np.nan)
    rmse = float(np.sqrt(np.mean(sol.fun ** 2)) * scale)
    return sol.x, std_err, rmse, bool(sol.success), str(sol.message)


def _build_result(method: str, output_file: str, names, x, std_err, rmse,
                  converged, message, predicted, derived=None) -> EstimationResult:
    """Assemble an EstimationResult from fit outputs."""
    estimates = [ParameterEstimate(name, float(v), float(e))
                 for name, v, e in zip(names, x, std_err)]
    finite = bool(np.all(np.isfinite(x)))
    return EstimationResult(
        method=method,
        output_file=output_file,
        estimates=estimates,
        rmse=rmse,
        predicted_cumulative=predicted if finite else None,
        converged=converged and finite,
        message=message,
        derived=dict(derived or {}),
    )


def estimate_si(observed: dict, population: float, contact_rate: float = 10.0) -> EstimationResult:
    """Fit the SI transmission rate beta to cumulative confirmed cases."""
    target = np.asarray(observed["confirmed"], dtype=float)
    days = target.size - 1
    scale = max(float(target.max()), 1.0)
    i0 = max(float(target[0]), 1.0)
    s0 = population - i0

    def simulate(beta: float) -> np.ndarray:
        model = SIModel({"N": population, "beta": beta, "r": contact_rate,
                         "S0": s0, "I0": i0, "days": days, "dt": ESTIMATION_DT})
        return model.run_simulation()["I"]

    def residual(p):
        return (simulate(p[0]) - target) / scale

    x, err, rmse, ok, msg = _fit(residual, [0.01], [1e-6], [1.0], scale)
    predicted = simulate(x[0]) if np.all(np.isfinite(x)) else None
    return _build_result("SI", "parameter_estimation.txt", ["beta"], x, err,
                         rmse, ok, msg, predicted)


def estimate_sir(observed: dict, population: float) -> EstimationResult:
    """Fit beta and gamma of the SIR model to active cases and removed cases."""
    infected = np.asarray(observed["active"], dtype=float)
    removed = np.asarray(observed["R"], dtype=float)
    days = infected.size - 1
    scale = max(float(infected.max()), float(removed.max()), 1.0)
    i0 = float(infected[0])
    r0 = float(removed[0])
    s0 = population - i0 - r0

    def simulate(beta: float, gamma: float) -> dict:
        model = SIRModel({"N": population, "beta": beta, "gamma": gamma,
                          "S0": s0, "I0": i0, "R0": r0,
                          "days": days, "dt": ESTIMATION_DT})
        return model.run_simulation()

    def residual(p):
        sim = simulate(p[0], p[1])
        return np.concatenate([(sim["I"] - infected) / scale,
                               (sim["R"] - removed) / scale])

    x, err, rmse, ok, msg = _fit(residual, [0.2, 0.1], [1e-6, 1e-6], [2.0, 2.0], scale)
    predicted = None
    derived = {}
    if np.all(np.isfinite(x)):
        sim = simulate(x[0], x[1])
        predicted = sim["I"] + sim["R"]
        derived["R0 = beta/gamma"] = float(x[0] / x[1])
    return _build_result("SIR", "parameter_estimation.txt", ["beta", "gamma"], x, err,
                         rmse, ok, msg, predicted, derived)


def estimate_seir(observed: dict, population: float, contact_rate: float = 20.0) -> EstimationResult:
    """Fit beta, sigma and gamma of the SEIR model (contact rate fixed)."""
    exposed = np.asarray(observed["E"], dtype=float)
    infected = np.asarray(observed["I"], dtype=float)
    removed = np.asarray(observed["R"], dtype=float)
    days = infected.size - 1
    scale = max(float(exposed.max()), float(infected.max()), float(removed.max()), 1.0)
    e0, i0, r0 = float(exposed[0]), float(infected[0]), float(removed[0])
    s0 = population - e0 - i0 - r0

    def simulate(beta: float, sigma: float, gamma: float) -> dict:
        model = SEIRModel({"N": population, "beta": beta, "sigma": sigma,
                           "gamma": gamma, "r": contact_rate, "S0": s0,
                           "E0": e0, "I0": i0, "R0": r0,
                           "days": days, "dt": ESTIMATION_DT})
        return model.run_simulation()

    def residual(p):
        sim = simulate(p[0], p[1], p[2])
        return np.concatenate([(sim["E"] - exposed) / scale,
                               (sim["I"] - infected) / scale,
                               (sim["R"] - removed) / scale])

    x, err, rmse, ok, msg = _fit(residual, [0.03, 0.1, 0.1],
                                 [1e-6, 1e-3, 1e-3], [0.5, 2.0, 2.0], scale)
    predicted = None
    derived = {}
    if np.all(np.isfinite(x)):
        sim = simulate(x[0], x[1], x[2])
        predicted = sim["E"] + sim["I"] + sim["R"]
        derived["R0 = r*beta/gamma"] = float(contact_rate * x[0] / x[2])
    return _build_result("SEIR", "parameter_estimation.txt",
                         ["beta", "sigma", "gamma"], x, err, rmse, ok, msg,
                         predicted, derived)


def estimate_all(observed: dict, population: float, contact_rate: float) -> list[EstimationResult]:
    """Fit SI, SIR and SEIR models and return their results in that order."""
    return [
        estimate_si(observed, population),
        estimate_sir(observed, population),
        estimate_seir(observed, population, contact_rate),
    ]


def _relative_error(value: float, error: float) -> float:
    """Standard error as a percentage of the fitted value."""
    if not np.isfinite(value) or value == 0 or not np.isfinite(error):
        return float("nan")
    return abs(error / value) * 100.0


def write_estimation_report(results: list[EstimationResult], path,
                            population: float) -> Path:
    """Write fitted values, standard errors and fit quality to a text file."""
    lines = [
        "Parameter estimation results",
        "Data: Hubei Province COVID-19 (data/epidemic_data.xlsx)",
        f"Total population N = {population:,.0f}",
        "Method: bounded least squares (scipy least_squares, TRF); "
        "error = standard error from the Jacobian.",
        "",
    ]
    for res in results:
        lines.append(f"[{res.method}] converged={res.converged} "
                     f"RMSE={res.rmse:.4f} (solver: {res.message})")
        for est in res.estimates:
            rel = _relative_error(est.fitted_value, est.error)
            lines.append(f"  {est.parameter_name:<8s} fitted = {est.fitted_value:.6f}  "
                         f"error = {est.error:.6f}  relative error = {rel:.2f}%")
        for name, value in res.derived.items():
            lines.append(f"  {name} = {value:.4f}")
        lines.append("")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
