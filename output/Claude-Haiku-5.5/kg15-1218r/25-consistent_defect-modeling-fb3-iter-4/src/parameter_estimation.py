"""Parameter estimation for SI, SIR and SEIR models fitted to processed epidemic data."""
from __future__ import annotations

import logging
import math
import os
from dataclasses import dataclass

import numpy as np
from scipy.optimize import least_squares

from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)


@dataclass
class EstimationResult:
    """One fitted parameter with its standard error."""

    parameter_name: str
    fitted_value: float
    error: float


@dataclass
class FitOutcome:
    """Result of fitting one model to the observed data."""

    model_name: str
    results: list
    rmse: float
    predicted_I: np.ndarray | None
    success: bool
    message: str


class ParameterEstimator:
    """Least-squares parameter fitting with scipy.optimize.least_squares."""

    def __init__(self, algorithm: str = "trf", convergence_tolerance: float = 1e-8,
                 fit_dt: float = 0.1) -> None:
        self.algorithm = algorithm
        self.convergence_tolerance = float(convergence_tolerance)
        self.fit_dt = float(fit_dt)

    # -------------------------------------------------------------- core solver
    def _least_squares(self, x0, lower, upper, simulate, observed, scale):
        """Fit parameters; returns (params, stderr, rmse, success, message)."""
        n_obs = int(sum(np.size(o) for o in observed))

        def residuals(p):
            try:
                sims = simulate(p)
                res = np.concatenate([
                    (np.asarray(s, dtype=float) - o) / scale for s, o in zip(sims, observed)
                ])
                if not np.all(np.isfinite(res)):
                    raise FloatingPointError("non-finite residual")
                return res
            except (ValueError, FloatingPointError, OverflowError, ZeroDivisionError):
                return np.full(n_obs, 1e3)

        tol = self.convergence_tolerance
        fit = least_squares(
            residuals, np.asarray(x0, dtype=float),
            bounds=(np.asarray(lower, dtype=float), np.asarray(upper, dtype=float)),
            method=self.algorithm, xtol=tol, ftol=tol, gtol=tol, max_nfev=500,
        )
        resid = fit.fun
        dof = max(n_obs - len(x0), 1)
        s2 = float(np.sum(resid ** 2) / dof)
        try:
            cov = np.linalg.pinv(fit.jac.T @ fit.jac) * s2
            stderr = np.sqrt(np.clip(np.diag(cov), 0.0, None))
        except (np.linalg.LinAlgError, ValueError):
            stderr = np.full(len(x0), np.nan)
        rmse = float(np.sqrt(np.mean(resid ** 2)) * scale)
        return fit.x, stderr, rmse, bool(fit.success), str(fit.message)

    @staticmethod
    def _scale(observed) -> float:
        peak = float(np.max(np.abs(np.concatenate([np.asarray(o, float) for o in observed]))))
        return peak if peak > 0 else 1.0

    # ------------------------------------------------------------ model fitting
    def fit_si(self, data: dict) -> FitOutcome:
        """Fit the SI transmission rate beta (with r=1) to the active infected series."""
        days = len(data["time"]) - 1
        s0 = float(data["S"][0] + data["E"][0])
        i0 = float(data["I"][0])
        observed = [data["I"]]

        def simulate(p):
            model = SIModel({"N": s0 + i0, "beta": p[0], "r": 1.0, "S0": s0, "I0": i0,
                             "days": days, "dt": self.fit_dt})
            return [model.run_simulation()["I"]]

        params, stderr, rmse, ok, msg = self._least_squares(
            [0.5], [0.0], [5.0], simulate, observed, self._scale(observed))
        results = [EstimationResult("beta", float(params[0]), float(stderr[0]))]
        return FitOutcome("SI", results, rmse, simulate(params)[0], ok, msg)

    def fit_sir(self, data: dict) -> FitOutcome:
        """Fit beta and gamma of the SIR model. Exposed individuals are merged into S."""
        n_pop = data["N"]
        days = len(data["time"]) - 1
        s0 = float(data["S"][0] + data["E"][0])
        i0 = float(data["I"][0])
        r0 = float(data["R"][0])
        observed = [data["I"], data["R"]]

        def simulate(p):
            model = SIRModel({"N": n_pop, "beta": p[0], "gamma": p[1], "S0": s0, "I0": i0,
                              "R0": r0, "days": days, "dt": self.fit_dt})
            out = model.run_simulation()
            return [out["I"], out["R"]]

        params, stderr, rmse, ok, msg = self._least_squares(
            [0.3, 0.1], [0.0, 0.0], [2.0, 2.0], simulate, observed, self._scale(observed))
        beta, gamma = float(params[0]), float(params[1])
        r0_value = beta / gamma if gamma > 0 else math.inf
        results = [
            EstimationResult("beta", beta, float(stderr[0])),
            EstimationResult("gamma", gamma, float(stderr[1])),
            EstimationResult("R0_beta_over_gamma", r0_value, math.nan),
        ]
        return FitOutcome("SIR", results, rmse, simulate(params)[0], ok, msg)

    def fit_seir(self, data: dict) -> FitOutcome:
        """Fit the effective transmission rate beta (r=1), sigma and gamma of SEIR."""
        n_pop = data["N"]
        days = len(data["time"]) - 1
        init = {"S0": float(data["S"][0]), "E0": float(data["E"][0]),
                "I0": float(data["I"][0]), "R0": float(data["R"][0])}
        observed = [data["I"], data["R"]]

        def simulate(p):
            model = SEIRModel({"N": n_pop, "beta": p[0], "sigma": p[1], "gamma": p[2],
                               "r": 1.0, "days": days, "dt": self.fit_dt, **init})
            out = model.run_simulation()
            return [out["I"], out["R"]]

        params, stderr, rmse, ok, msg = self._least_squares(
            [0.3, 0.2, 0.1], [0.0, 0.0, 0.0], [2.0, 2.0, 2.0], simulate, observed,
            self._scale(observed))
        beta, sigma, gamma = (float(v) for v in params)
        r0_value = beta / gamma if gamma > 0 else math.inf
        results = [
            EstimationResult("beta_effective", beta, float(stderr[0])),
            EstimationResult("sigma", sigma, float(stderr[1])),
            EstimationResult("gamma", gamma, float(stderr[2])),
            EstimationResult("R0_beta_over_gamma", r0_value, math.nan),
        ]
        return FitOutcome("SEIR", results, rmse, simulate(params)[0], ok, msg)

    def estimate_all(self, data: dict) -> dict[str, FitOutcome]:
        """Fit SI, SIR and SEIR; a failing fit is reported without stopping the others."""
        outcomes: dict[str, FitOutcome] = {}
        for name, func in (("SI", self.fit_si), ("SIR", self.fit_sir), ("SEIR", self.fit_seir)):
            try:
                outcomes[name] = func(data)
                logger.info("%s fit finished: success=%s rmse=%.4g",
                            name, outcomes[name].success, outcomes[name].rmse)
            except Exception as exc:  # noqa: BLE001
                logger.error("%s parameter estimation failed: %s", name, exc)
                outcomes[name] = FitOutcome(name, [], math.nan, None, False, str(exc))
        return outcomes


def write_estimation_report(path: str, outcomes: dict[str, FitOutcome], data: dict) -> None:
    """Write fitted parameter values, standard errors and fit quality to a text file."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    dates = data.get("dates", [])
    window = f"{dates[0]} to {dates[-1]}" if dates else "unknown"
    lines = [
        "Parameter estimation results",
        f"Population N: {data['N']:.0f}",
        f"Observation window: {len(data['time'])} days ({window})",
        "Fitting method: least squares (scipy.optimize.least_squares)",
        "Standard errors are computed from the Jacobian at the solution.",
        "",
    ]
    for name, outcome in outcomes.items():
        lines.append(f"[{name}] success={outcome.success} rmse={outcome.rmse:.6g}")
        lines.append(f"message: {outcome.message}")
        lines.append("parameter\tfitted_value\tstandard_error")
        for res in outcome.results:
            lines.append(f"{res.parameter_name}\t{res.fitted_value:.6g}\t{res.error:.6g}")
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
