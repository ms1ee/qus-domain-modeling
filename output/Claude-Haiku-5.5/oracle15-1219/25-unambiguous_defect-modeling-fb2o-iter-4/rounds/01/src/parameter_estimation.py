"""Parameter estimation for SI, SIR and SEIR models fitted to observed series."""

import datetime
import logging
import math
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import least_squares, minimize

from models.si_model import SIModel
from models.sir_model import SIRModel
from models.seir_model import SEIRModel
from reporting import write_text_file

logger = logging.getLogger(__name__)

PENALTY = 1e12


@dataclass
class EstimationAlgorithm:
    """Configuration of one optimisation algorithm."""

    name: str
    max_iterations: int = 500
    tolerance: float = 1e-10


@dataclass
class ParameterEstimate:
    """A fitted parameter with its standard error."""

    parameter_name: str
    fitted_value: float
    error: float


@dataclass
class FitResult:
    """Outcome of fitting one model to data."""

    model_name: str
    estimates: list
    sse: float
    rmse: float
    algorithm: str
    predictions: dict = field(default_factory=dict)


def _as_series(name, values):
    arr = np.asarray(values, dtype=float)
    if arr.ndim != 1 or arr.size < 3:
        raise ValueError(f"{name} must be a 1-D series with at least 3 values")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contains non-finite values")
    return arr


def _check_same_length(*arrays):
    if len({a.size for a in arrays}) != 1:
        raise ValueError("observed series must have the same length")


def _standard_errors(residual_fn, theta, lower, upper):
    """Standard errors from a finite-difference Jacobian: sqrt(diag(s2 (J'J)^-1))."""
    base = residual_fn(theta)
    n, p = base.size, theta.size
    jac = np.zeros((n, p))
    for j in range(p):
        step = max(1e-6, 1e-4 * abs(theta[j]))
        hi = theta.copy()
        lo = theta.copy()
        hi[j] = min(theta[j] + step, upper[j])
        lo[j] = max(theta[j] - step, lower[j])
        span = hi[j] - lo[j]
        if span <= 0:
            continue
        jac[:, j] = (residual_fn(hi) - residual_fn(lo)) / span
    dof = max(n - p, 1)
    sigma2 = float(np.sum(base ** 2)) / dof
    try:
        cov = np.linalg.pinv(jac.T @ jac) * sigma2
        return np.sqrt(np.abs(np.diag(cov)))
    except np.linalg.LinAlgError:
        return np.full(p, np.nan)


class ParameterEstimator:
    """Fits SI, SIR and SEIR models with several optimisation algorithms.

    The algorithm giving the smallest sum of squared errors is kept.
    """

    def __init__(self, data_source="", output_file=None, algorithms=None):
        self.data_source = data_source
        self.output_file = output_file
        self.algorithms = list(algorithms) if algorithms else [
            EstimationAlgorithm("least_squares", 300, 1e-10),
            EstimationAlgorithm("nelder_mead", 3000, 1e-10),
        ]

    # ------------------------------------------------------------------ #
    # Generic fitting machinery
    # ------------------------------------------------------------------ #
    def _fit(self, model_name, residual_fn, simulate_fn, x0, lower, upper, names):
        x0 = np.clip(np.asarray(x0, dtype=float), lower, upper)
        lower = np.asarray(lower, dtype=float)
        upper = np.asarray(upper, dtype=float)
        best = None
        for algo in self.algorithms:
            try:
                if algo.name == "least_squares":
                    sol = least_squares(
                        residual_fn, x0, bounds=(lower, upper),
                        xtol=algo.tolerance, ftol=algo.tolerance,
                        gtol=algo.tolerance, max_nfev=algo.max_iterations)
                    theta = np.asarray(sol.x, dtype=float)
                elif algo.name == "nelder_mead":
                    sol = minimize(
                        lambda th: float(np.sum(residual_fn(th) ** 2)), x0,
                        method="Nelder-Mead", bounds=list(zip(lower, upper)),
                        options={"maxiter": algo.max_iterations,
                                 "xatol": algo.tolerance, "fatol": algo.tolerance})
                    theta = np.asarray(sol.x, dtype=float)
                else:
                    logger.warning("unknown estimation algorithm %s", algo.name)
                    continue
                theta = np.clip(theta, lower, upper)
                sse = float(np.sum(residual_fn(theta) ** 2))
                if not math.isfinite(sse):
                    continue
                logger.info("%s fit with %s: SSE=%.6g", model_name, algo.name, sse)
                if best is None or sse < best[1]:
                    best = (theta, sse, algo.name)
            except Exception as exc:  # a failing algorithm must not stop the others
                logger.warning("%s fit with %s failed: %s", model_name, algo.name, exc)
        if best is None:
            raise RuntimeError(f"all estimation algorithms failed for {model_name}")

        theta, sse, algo_name = best
        errors = _standard_errors(residual_fn, theta, lower, upper)
        n_obs = residual_fn(theta).size
        estimates = [ParameterEstimate(name, float(value), float(err))
                     for name, value, err in zip(names, theta, errors)]
        predictions = simulate_fn(theta)
        return FitResult(model_name=model_name, estimates=estimates, sse=sse,
                         rmse=math.sqrt(sse / max(n_obs, 1)), algorithm=algo_name,
                         predictions=predictions)

    # ------------------------------------------------------------------ #
    # Model-specific fits
    # ------------------------------------------------------------------ #
    def estimate_si(self, I_obs, population):
        """Fit the transmission rate beta of the SI model (r = 1) to I(t)."""
        I_obs = _as_series("I_obs", I_obs)
        days = I_obs.size - 1
        N = float(population)
        I0 = float(I_obs[0])
        if N - I0 < 0:
            raise ValueError("initial infectious count exceeds the population")

        def simulate(theta):
            res = SIModel({"N": N, "beta": float(theta[0]), "r": 1.0,
                           "S0": N - I0, "I0": I0, "days": days, "dt": 1.0}).run_simulation()
            return {"S": res["S"], "I": res["I"]}

        def residual(theta):
            try:
                pred = simulate(theta)["I"]
            except ValueError:
                return np.full(days, PENALTY)
            return pred[1:] - I_obs[1:]

        return self._fit("SI", residual, simulate, [0.3], [1e-6], [5.0], ["beta"])

    def estimate_sir(self, I_obs, R_obs, population):
        """Fit beta and gamma of the SIR model to I(t) and R(t)."""
        I_obs = _as_series("I_obs", I_obs)
        R_obs = _as_series("R_obs", R_obs)
        _check_same_length(I_obs, R_obs)
        days = I_obs.size - 1
        N = float(population)
        I0, R0 = float(I_obs[0]), float(R_obs[0])
        S0 = N - I0 - R0
        if S0 < 0:
            raise ValueError("initial infectious + recovered exceed the population")

        def simulate(theta):
            res = SIRModel({"N": N, "beta": float(theta[0]), "gamma": float(theta[1]),
                            "S0": S0, "I0": I0, "R0": R0, "days": days,
                            "dt": 1.0}).run_simulation()
            return {"S": res["S"], "I": res["I"], "R": res["R"]}

        def residual(theta):
            try:
                pred = simulate(theta)
            except ValueError:
                return np.full(2 * days, PENALTY)
            return np.concatenate([pred["I"][1:] - I_obs[1:], pred["R"][1:] - R_obs[1:]])

        return self._fit("SIR", residual, simulate, [0.3, 0.1], [1e-6, 1e-6],
                         [5.0, 5.0], ["beta", "gamma"])

    def estimate_seir(self, E_obs, I_obs, R_obs, population):
        """Fit beta, sigma and gamma of the SEIR model (contact_rate = 1) to I and R."""
        E_obs = _as_series("E_obs", E_obs)
        I_obs = _as_series("I_obs", I_obs)
        R_obs = _as_series("R_obs", R_obs)
        _check_same_length(E_obs, I_obs, R_obs)
        days = I_obs.size - 1
        N = float(population)
        E0, I0, R0 = float(E_obs[0]), float(I_obs[0]), float(R_obs[0])
        S0 = N - E0 - I0 - R0
        if S0 < 0:
            raise ValueError("initial compartments exceed the population")

        def simulate(theta):
            res = SEIRModel({"N": N, "beta": float(theta[0]), "sigma": float(theta[1]),
                             "gamma": float(theta[2]), "contact_rate": 1.0,
                             "S0": S0, "E0": E0, "I0": I0, "R0": R0,
                             "days": days, "dt": 1.0}).run_simulation()
            return {"S": res["S"], "E": res["E"], "I": res["I"], "R": res["R"]}

        def residual(theta):
            try:
                pred = simulate(theta)
            except ValueError:
                return np.full(2 * days, PENALTY)
            return np.concatenate([pred["I"][1:] - I_obs[1:], pred["R"][1:] - R_obs[1:]])

        return self._fit("SEIR", residual, simulate, [0.3, 0.2, 0.1],
                         [1e-6, 1e-6, 1e-6], [5.0, 5.0, 5.0],
                         ["beta", "sigma", "gamma"])

    # ------------------------------------------------------------------ #
    # Reporting
    # ------------------------------------------------------------------ #
    def write_report(self, fits):
        """Write output/results/parameter_estimation.txt and return its path."""
        lines = [
            "Parameter estimation results",
            f"data source: {self.data_source}",
            f"generated: {datetime.datetime.now():%Y-%m-%d %H:%M:%S}",
            "algorithms: " + ", ".join(a.name for a in self.algorithms),
            "",
        ]
        for key in ("SI", "SIR", "SEIR"):
            fit = fits.get(key)
            if fit is None:
                lines.extend([f"[{key}] not estimated", ""])
                continue
            lines.append(f"[{key}] best algorithm: {fit.algorithm}")
            lines.append(f"SSE={fit.sse:.6e}  RMSE={fit.rmse:.6f}")
            lines.append(f"{'parameter':<12}{'fitted_value':>16}{'std_error':>16}"
                         f"{'relative_error_%':>18}")
            for est in fit.estimates:
                rel = (100.0 * est.error / abs(est.fitted_value)
                       if est.fitted_value else float("nan"))
                lines.append(f"{est.parameter_name:<12}{est.fitted_value:>16.8g}"
                             f"{est.error:>16.6g}{rel:>18.4g}")
            values = {e.parameter_name: e.fitted_value for e in fit.estimates}
            if key == "SIR" and values.get("gamma"):
                lines.append(f"derived R0 = beta/gamma = {values['beta'] / values['gamma']:.6g}")
            if key == "SEIR" and values.get("gamma"):
                lines.append(f"derived R0 = beta/gamma = {values['beta'] / values['gamma']:.6g}")
            lines.append("")
        return write_text_file(self.output_file, lines)
