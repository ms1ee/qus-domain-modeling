"""Parameter estimation for the SIR and SEIR models fitted to processed COVID-19 data."""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

from models.common import check_positive

logger = logging.getLogger(__name__)

MODEL_COMPARTMENTS = {"SIR": ("S", "I", "R"), "SEIR": ("S", "E", "I", "R")}
MODEL_PARAMETERS = {"SIR": ("beta", "gamma"), "SEIR": ("beta_eff", "sigma", "gamma")}


@dataclass
class ParameterEstimate:
    """A fitted parameter with its standard error."""

    parameter_name: str
    value: float
    error: float


@dataclass
class FitResult:
    """Outcome of one model fit."""

    model_name: str
    algorithm: str
    estimates: list = field(default_factory=list)
    rmse: float = float("nan")
    success: bool = False
    message: str = ""
    predictions: dict = field(default_factory=dict)
    time: np.ndarray = field(default_factory=lambda: np.zeros(0))


def _rhs_factory(model_name: str, params, population: float):
    """Right-hand side of the ODE for the given model and parameter vector."""
    if model_name == "SIR":
        beta, gamma = params

        def rhs(_t, y):
            s, i, _ = y
            new = beta * s * i / population
            return np.array([-new, new - gamma * i, gamma * i])
    else:
        beta, sigma, gamma = params

        def rhs(_t, y):
            s, e, i, _ = y
            new = beta * s * i / population
            return np.array([-new, new - sigma * e, sigma * e - gamma * i, gamma * i])
    return rhs


def _simulate(model_name: str, params, t: np.ndarray, y0, population: float) -> dict:
    """Integrate the model and return a dict of compartment arrays sampled at ``t``."""
    rhs = _rhs_factory(model_name, params, population)
    sol = solve_ivp(rhs, (t[0], t[-1]), y0, t_eval=t, method="LSODA", rtol=1e-6, atol=1e-8)
    if not sol.success or sol.y.shape[1] != t.size:
        raise RuntimeError(f"ODE integration failed: {sol.message}")
    return dict(zip(MODEL_COMPARTMENTS[model_name], sol.y))


def _standard_errors(result) -> np.ndarray:
    """Asymptotic standard errors from the Gauss-Newton approximation of the covariance."""
    jac = result.jac
    m, n = jac.shape
    dof = max(m - n, 1)
    s2 = 2.0 * result.cost / dof
    cov = np.linalg.pinv(jac.T @ jac) * s2
    return np.sqrt(np.abs(np.diag(cov)))


class ParameterEstimator:
    """Least-squares fitting of SIR and SEIR models with multi-start optimisation."""

    def __init__(self, algorithm: str = "trf", convergence_tolerance: float = 1e-8):
        if algorithm not in ("trf", "dogbox"):
            raise ValueError("algorithm must be 'trf' or 'dogbox'")
        self.algorithm = algorithm
        self.convergence_tolerance = check_positive("convergence_tolerance",
                                                    convergence_tolerance)

    def fit_sir(self, time, infectious, recovered, population) -> FitResult:
        """Fit beta and gamma to active infections and recovered counts."""
        t = np.asarray(time, dtype=float)
        infectious = np.asarray(infectious, dtype=float)
        recovered = np.asarray(recovered, dtype=float)
        n_pop = check_positive("population", population)
        i0 = max(float(infectious[0]), 1.0)
        r0 = float(recovered[0])
        y0 = [n_pop - i0 - r0, i0, r0]
        observed = {"I": infectious, "R": recovered}
        starts = [(b, g) for b in (0.1, 0.3, 0.8) for g in (0.05, 0.15, 0.4)]
        bounds = ([1e-6, 1e-6], [10.0, 10.0])
        return self._fit("SIR", t, observed, y0, n_pop, starts, bounds)

    def fit_seir(self, time, exposed, infectious, recovered, population) -> FitResult:
        """Fit the effective transmission, sigma and gamma to E, I and R."""
        t = np.asarray(time, dtype=float)
        exposed = np.asarray(exposed, dtype=float)
        infectious = np.asarray(infectious, dtype=float)
        recovered = np.asarray(recovered, dtype=float)
        n_pop = check_positive("population", population)
        e0 = max(float(exposed[0]), 0.0)
        i0 = max(float(infectious[0]), 1.0)
        r0 = float(recovered[0])
        y0 = [n_pop - e0 - i0 - r0, e0, i0, r0]
        observed = {"E": exposed, "I": infectious, "R": recovered}
        starts = [(b, s, g) for b in (0.2, 0.6, 1.2) for s in (0.05, 0.2)
                  for g in (0.05, 0.2)]
        bounds = ([1e-6, 1e-3, 1e-6], [10.0, 10.0, 10.0])
        return self._fit("SEIR", t, observed, y0, n_pop, starts, bounds)

    def _fit(self, model_name, t, observed, y0, population, starts, bounds) -> FitResult:
        """Run least_squares from each start and keep the best solution."""
        comps = list(observed)
        scales = {c: max(float(np.max(np.abs(observed[c]))), 1.0) for c in comps}
        n_res = len(comps) * t.size
        tol = self.convergence_tolerance

        def residuals(p):
            try:
                sim = _simulate(model_name, p, t, y0, population)
            except RuntimeError:
                return np.full(n_res, 1e3)
            return np.concatenate([(sim[c] - observed[c]) / scales[c] for c in comps])

        best = None
        for start in starts:
            try:
                res = least_squares(residuals, np.array(start, dtype=float), bounds=bounds,
                                    method=self.algorithm, xtol=tol, ftol=tol, gtol=tol,
                                    max_nfev=500)
            except (ValueError, RuntimeError, FloatingPointError) as exc:
                logger.warning("%s fit from start %s failed: %s", model_name, start, exc)
                continue
            if best is None or res.cost < best.cost:
                best = res

        names = MODEL_PARAMETERS[model_name]
        if best is None:
            estimates = [ParameterEstimate(n, float("nan"), float("nan")) for n in names]
            return FitResult(model_name, self.algorithm, estimates, message="all starts failed")

        errors = _standard_errors(best)
        try:
            sim = _simulate(model_name, best.x, t, y0, population)
            sq = [np.mean((sim[c] - observed[c]) ** 2) for c in comps]
            rmse = float(math.sqrt(np.mean(sq)))
            predictions = {c: sim[c] for c in sim}
        except RuntimeError as exc:
            logger.warning("Final simulation for %s failed: %s", model_name, exc)
            rmse = float("nan")
            predictions = {}
        estimates = [ParameterEstimate(n, float(v), float(e))
                     for n, v, e in zip(names, best.x, errors)]
        success = bool(best.success and np.isfinite(best.cost))
        logger.info("%s fit: %s (rmse=%.4g, success=%s)", model_name,
                    ", ".join(f"{e.parameter_name}={e.value:.4g}" for e in estimates),
                    rmse, success)
        return FitResult(model_name, self.algorithm, estimates, rmse, success,
                         best.message, predictions, t)


def write_estimation_report(results, path) -> str:
    """Write parameter values, standard errors and derived R0 for each fit.

    Returns:
        The path of the written file as a string.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Parameter estimation results", "=" * 28,
             "Data: Hubei Province COVID-19 daily compartments (see output/data)", ""]
    for res in results:
        lines.append(f"Model: {res.model_name}")
        lines.append(f"Algorithm: {res.algorithm}")
        lines.append(f"Converged: {res.success} ({res.message})")
        lines.append(f"RMSE (individuals): {res.rmse:.4f}")
        lines.append(f"{'Parameter':<14}{'Value':>16}{'Std. error':>16}")
        values = {}
        for est in res.estimates:
            lines.append(f"{est.parameter_name:<14}{est.value:>16.6g}{est.error:>16.6g}")
            values[est.parameter_name] = est.value
        if res.model_name == "SIR" and values.get("gamma"):
            lines.append(f"Derived R0 = beta/gamma = {values['beta'] / values['gamma']:.4f}")
        if res.model_name == "SEIR" and values.get("gamma"):
            lines.append(f"Derived R0 = beta_eff/gamma = {values['beta_eff'] / values['gamma']:.4f}")
            if values.get("sigma"):
                lines.append(f"Mean incubation period 1/sigma = {1.0 / values['sigma']:.3f} days")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    logger.info("Parameter estimation written to %s", path)
    return str(path)
