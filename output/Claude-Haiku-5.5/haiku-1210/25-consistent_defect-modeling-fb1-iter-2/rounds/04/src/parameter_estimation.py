"""Parameter estimation for SI, SIR and SEIR models fitted to observed data."""

import logging
import math
import os
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import least_squares, minimize

from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

SUPPORTED_ALGORITHMS = ("least_squares", "nelder_mead")


@dataclass
class ParameterEstimate:
    """A fitted parameter with its standard error."""

    parameterName: str
    fittedValue: float
    error: float


@dataclass
class EstimationResult:
    """Fit outcome for one model."""

    modelName: str
    estimates: list = field(default_factory=list)
    rmse: float = float("nan")
    sse: float = float("nan")
    n_observations: int = 0
    converged: bool = False
    message: str = ""


def simulate_model(model_name, params, initial, N, days):
    """Simulate SI, SIR or SEIR with given parameters and observed initial values.

    The contact rate r of the SI and SEIR models is fixed to 1, so the fitted
    beta is the effective transmission coefficient beta*r.
    """
    N = int(round(N))
    days = int(days)
    I0 = int(round(initial["I0"]))
    R0 = int(round(initial.get("R0", 0.0)))
    E0 = int(round(initial.get("E0", 0.0)))
    if model_name == "SI":
        cfg = {"N": N, "beta": float(params["beta"]), "r": 1.0,
               "S0": N - I0, "I0": I0, "days": days, "dt": 1.0}
        out = SIModel(cfg).run_simulation()
        return {"I": out["I"]}
    if model_name == "SIR":
        cfg = {"N": N, "beta": float(params["beta"]), "gamma": float(params["gamma"]),
               "S0": N - I0 - R0, "I0": I0, "R0": R0, "days": days, "dt": 1.0}
        out = SIRModel(cfg).run_simulation()
        return {"I": out["I"], "R": out["R"]}
    if model_name == "SEIR":
        cfg = {"N": N, "beta": float(params["beta"]), "sigma": float(params["sigma"]),
               "gamma": float(params["gamma"]), "r": 1.0,
               "S0": N - E0 - I0 - R0, "E0": E0, "I0": I0, "R0": R0,
               "days": days, "dt": 1.0}
        out = SEIRModel(cfg).run_simulation()
        return {"E": out["E"], "I": out["I"], "R": out["R"]}
    raise ValueError(f"unknown model '{model_name}'")


class ParameterEstimator:
    """Fits model parameters to observed I (and R, E) series.

    algorithmName : "least_squares" (trust-region reflective) or "nelder_mead"
    maxIterations : maximum function evaluations / iterations
    """

    def __init__(self, algorithmName="least_squares", maxIterations=500):
        if algorithmName not in SUPPORTED_ALGORITHMS:
            raise ValueError(
                f"unsupported algorithm '{algorithmName}'; choose from {SUPPORTED_ALGORITHMS}"
            )
        if int(maxIterations) <= 0:
            raise ValueError("maxIterations must be positive")
        self.algorithmName = algorithmName
        self.maxIterations = int(maxIterations)

    # ------------------------------------------------------------------
    def fit_si(self, observed, N):
        I_obs = np.asarray(observed["I"], dtype=float)
        initial = {"I0": I_obs[0]}
        days = len(I_obs) - 1

        def residual(p):
            pred = simulate_model("SI", {"beta": p[0]}, initial, N, days)
            return pred["I"] - I_obs

        return self._fit("SI", ["beta"], [0.1], [0.0], [10.0], residual)

    def fit_sir(self, observed, N):
        I_obs = np.asarray(observed["I"], dtype=float)
        R_obs = np.asarray(observed["R"], dtype=float)
        initial = {"I0": I_obs[0], "R0": R_obs[0]}
        days = len(I_obs) - 1

        def residual(p):
            pred = simulate_model("SIR", {"beta": p[0], "gamma": p[1]}, initial, N, days)
            return np.concatenate([pred["I"] - I_obs, pred["R"] - R_obs])

        return self._fit("SIR", ["beta", "gamma"], [0.1, 0.05],
                         [0.0, 0.0], [5.0, 5.0], residual)

    def fit_seir(self, observed, N):
        E_obs = np.asarray(observed["E"], dtype=float)
        I_obs = np.asarray(observed["I"], dtype=float)
        R_obs = np.asarray(observed["R"], dtype=float)
        initial = {"E0": E_obs[0], "I0": I_obs[0], "R0": R_obs[0]}
        days = len(I_obs) - 1

        def residual(p):
            params = {"beta": p[0], "sigma": p[1], "gamma": p[2]}
            pred = simulate_model("SEIR", params, initial, N, days)
            return np.concatenate([pred["I"] - I_obs, pred["R"] - R_obs])

        return self._fit("SEIR", ["beta", "sigma", "gamma"], [0.3, 0.2, 0.1],
                         [0.0, 0.0, 0.0], [5.0, 5.0, 5.0], residual)

    # ------------------------------------------------------------------
    def _fit(self, model_name, names, x0, lower, upper, residual_fn):
        lower = np.asarray(lower, dtype=float)
        upper = np.asarray(upper, dtype=float)
        start = np.clip(np.asarray(x0, dtype=float), lower, upper)
        try:
            if self.algorithmName == "least_squares":
                res = least_squares(
                    residual_fn, start, bounds=(lower, upper),
                    max_nfev=self.maxIterations, x_scale="jac",
                )
                params, converged, message = res.x, bool(res.success), str(res.message)
            else:
                res = minimize(
                    lambda p: float(np.sum(residual_fn(p) ** 2)), start,
                    method="Nelder-Mead", bounds=list(zip(lower, upper)),
                    options={"maxiter": self.maxIterations, "xatol": 1e-8, "fatol": 1e-6},
                )
                params, converged, message = res.x, bool(res.success), str(res.message)
        except Exception as exc:
            logger.error("fit of %s failed: %s", model_name, exc)
            raise

        params = np.clip(params, lower, upper)
        residuals = residual_fn(params)
        sse = float(np.sum(residuals ** 2))
        n_obs = int(residuals.size)
        rmse = math.sqrt(sse / n_obs) if n_obs else float("nan")
        errors = self._standard_errors(residual_fn, params, lower, upper)
        estimates = [
            ParameterEstimate(name, float(value), float(err))
            for name, value, err in zip(names, params, errors)
        ]
        logger.info("%s fit: %s RMSE=%.4f", model_name,
                    ", ".join(f"{e.parameterName}={e.fittedValue:.6g}" for e in estimates), rmse)
        return EstimationResult(model_name, estimates, rmse, sse, n_obs, converged, message)

    @staticmethod
    def _standard_errors(residual_fn, params, lower, upper):
        """Standard errors from the finite-difference Jacobian at the solution."""
        base = residual_fn(params)
        m, p = base.size, params.size
        jac = np.zeros((m, p))
        for i in range(p):
            h = 1e-6 * max(1.0, abs(params[i]))
            lo = max(params[i] - h, lower[i])
            hi = min(params[i] + h, upper[i])
            if hi <= lo:
                continue
            p_lo = params.copy()
            p_hi = params.copy()
            p_lo[i], p_hi[i] = lo, hi
            jac[:, i] = (residual_fn(p_hi) - residual_fn(p_lo)) / (hi - lo)
        dof = max(m - p, 1)
        sigma2 = float(np.sum(base ** 2)) / dof
        try:
            cov = sigma2 * np.linalg.pinv(jac.T @ jac)
            return np.sqrt(np.abs(np.diag(cov)))
        except np.linalg.LinAlgError:
            return np.full(p, float("nan"))


def write_estimation_report(path, results, algorithm, source_description):
    """Write fitted parameter values, standard errors and fit statistics."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    lines = [
        "Parameter estimation results",
        f"Algorithm: {algorithm}",
        f"Data source: {source_description}",
        "",
    ]
    for result in results:
        lines.append(f"Model: {result.modelName}")
        lines.append(f"  observations used: {result.n_observations}")
        lines.append(f"  converged: {result.converged} ({result.message})")
        for est in result.estimates:
            lines.append(
                f"  {est.parameterName} = {est.fittedValue:.6f} (standard error {est.error:.6f})"
            )
        lines.append(f"  SSE = {result.sse:.4f}")
        lines.append(f"  RMSE = {result.rmse:.4f}")
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return path
