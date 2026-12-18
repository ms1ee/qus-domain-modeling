"""Parameter estimation for SI, SIR and SEIR models fitted to the processed data."""

from __future__ import annotations

import logging
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import least_squares, minimize

from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)


class EstimationResult:
    """Fitted value and uncertainty of one parameter."""

    def __init__(
        self,
        model_name: str,
        parameter_name: str,
        fitted_value: float,
        estimation_error: float,
        relative_error: float,
    ) -> None:
        self.model_name = model_name
        self.parameter_name = parameter_name
        self.fitted_value = fitted_value
        self.estimation_error = estimation_error
        self.relative_error = relative_error

    def __repr__(self) -> str:
        return (
            f"EstimationResult({self.model_name}.{self.parameter_name}="
            f"{self.fitted_value:.6g} +/- {self.estimation_error:.3g})"
        )


class ParameterEstimator:
    """Fits SI, SIR and SEIR models to daily S/E/I/R estimates by least squares."""

    ALGORITHM = "multi-start trust-region least squares (TRF) with Nelder-Mead refinement"

    def __init__(self, states: pd.DataFrame, population: float, dt: float = 0.2) -> None:
        missing = {"S", "E", "I", "R"} - set(states.columns)
        if missing:
            raise ValueError(f"states table lacks columns: {sorted(missing)}")
        if len(states) < 3:
            raise ValueError("at least three observations are required for estimation")
        self.states = states.reset_index(drop=True)
        self.population = int(round(float(population)))
        self.dt = float(dt)
        self.days = len(self.states) - 1
        self.I_obs = self.states["I"].to_numpy(dtype=float)
        self.R_obs = self.states["R"].to_numpy(dtype=float)
        self.E_obs = self.states["E"].to_numpy(dtype=float)
        self.scale_I = max(1.0, float(np.max(np.abs(self.I_obs))))
        self.scale_R = max(1.0, float(np.max(np.abs(self.R_obs))))
        self.scale_E = max(1.0, float(np.max(np.abs(self.E_obs))))
        self.results: dict[str, list[EstimationResult]] = {}
        self.predictions: dict[str, dict[str, np.ndarray]] = {}
        self.fit_info: dict[str, dict] = {}

    # ------------------------------------------------------- simulations
    def _simulate_si(self, beta: float) -> dict:
        i0 = float(self.I_obs[0])
        out = SIModel(
            {
                "N": self.population,
                "beta": float(beta),
                "r": 1.0,
                "S0": self.population - i0,
                "I0": i0,
                "days": self.days,
                "dt": self.dt,
            }
        ).run_simulation()
        return {"I": out["I"]}

    def _simulate_sir(self, beta: float, gamma: float) -> dict:
        i0 = float(self.I_obs[0])
        r0 = float(self.R_obs[0])
        out = SIRModel(
            {
                "N": self.population,
                "beta": float(beta),
                "gamma": float(gamma),
                "S0": self.population - i0 - r0,
                "I0": i0,
                "R0": r0,
                "days": self.days,
                "dt": self.dt,
            }
        ).run_simulation()
        return {"I": out["I"], "R": out["R"]}

    def _simulate_seir(self, beta: float, sigma: float, gamma: float) -> dict:
        e0 = float(self.E_obs[0])
        i0 = float(self.I_obs[0])
        r0 = float(self.R_obs[0])
        out = SEIRModel(
            {
                "N": self.population,
                "beta": float(beta),
                "sigma": float(sigma),
                "gamma": float(gamma),
                "r": 1.0,
                "S0": self.population - e0 - i0 - r0,
                "E0": e0,
                "I0": i0,
                "R0": r0,
                "days": self.days,
                "dt": self.dt,
            }
        ).run_simulation()
        return {"E": out["E"], "I": out["I"], "R": out["R"]}

    # ------------------------------------------------------- optimisation
    @staticmethod
    def _guarded(residual, size: int):
        """Return a residual function that penalises invalid parameter values."""

        def wrapped(theta):
            try:
                values = np.asarray(residual(theta), dtype=float)
            except ValueError:
                return np.full(size, 1e3)
            if not np.all(np.isfinite(values)):
                return np.full(size, 1e3)
            return values

        return wrapped

    def _fit(self, residual, starts, lower, upper):
        """Multi-start least squares, Nelder-Mead refinement and covariance estimate."""
        lower = np.asarray(lower, dtype=float)
        upper = np.asarray(upper, dtype=float)
        best = None
        for x0 in starts:
            res = least_squares(
                residual, np.asarray(x0, dtype=float), bounds=(lower, upper), method="trf", x_scale="jac"
            )
            if best is None or res.cost < best.cost:
                best = res

        def sse(theta):
            values = residual(np.clip(theta, lower, upper))
            return float(np.sum(values ** 2))

        nm = minimize(
            sse,
            best.x,
            method="Nelder-Mead",
            options={"maxfev": 300, "xatol": 1e-6, "fatol": 1e-10},
        )
        start = np.clip(nm.x, lower, upper) if sse(nm.x) < 2.0 * best.cost else best.x
        final = least_squares(residual, start, bounds=(lower, upper), method="trf", x_scale="jac")
        if final.cost > best.cost:
            final = best

        x = np.clip(final.x, lower, upper)
        jac = final.jac
        m = final.fun.size
        n = x.size
        dof = max(m - n, 1)
        s2 = 2.0 * final.cost / dof
        try:
            cov = np.linalg.pinv(jac.T @ jac) * s2
            se = np.sqrt(np.clip(np.diag(cov), 0.0, None))
        except np.linalg.LinAlgError:
            se = np.full(n, math.nan)
        return x, se, float(final.cost), str(final.message)

    @staticmethod
    def _rmse(pred: np.ndarray, obs: np.ndarray) -> float:
        return float(np.sqrt(np.mean((np.asarray(pred) - np.asarray(obs)) ** 2)))

    def _store(self, model, names, x, se, cost, message, predictions, r0):
        results = []
        for name, value, error in zip(names, x, se):
            rel = float(error) / abs(float(value)) if float(value) != 0 else math.nan
            results.append(EstimationResult(model, name, float(value), float(error), rel))
        self.results[model] = results
        self.predictions[model] = predictions
        info = {"cost": cost, "message": message, "basic_reproduction_number": r0}
        if "I" in predictions:
            info["rmse_I"] = self._rmse(predictions["I"], self.I_obs)
        if "R" in predictions:
            info["rmse_R"] = self._rmse(predictions["R"], self.R_obs)
        if "E" in predictions:
            info["rmse_E"] = self._rmse(predictions["E"], self.E_obs)
        self.fit_info[model] = info

    # ------------------------------------------------------- public fits
    def fit_si(self) -> list[EstimationResult]:
        """Fit beta of the SI model to the infectious series."""

        def residual(theta):
            return (self._simulate_si(theta[0])["I"] - self.I_obs) / self.scale_I

        guarded = self._guarded(residual, self.I_obs.size)
        x, se, cost, message = self._fit(guarded, [[0.05], [0.2], [0.5]], [0.0], [5.0])
        predictions = self._simulate_si(x[0])
        self._store("SI", ["beta"], x, se, cost, message, predictions, math.nan)
        return self.results["SI"]

    def fit_sir(self) -> list[EstimationResult]:
        """Fit beta and gamma of the SIR model to infectious and recovered series."""

        def residual(theta):
            pred = self._simulate_sir(theta[0], theta[1])
            return np.concatenate(
                [(pred["I"] - self.I_obs) / self.scale_I, (pred["R"] - self.R_obs) / self.scale_R]
            )

        guarded = self._guarded(residual, 2 * self.I_obs.size)
        x, se, cost, message = self._fit(
            guarded,
            [[0.2, 0.05], [0.5, 0.1], [1.0, 0.3]],
            [0.0, 0.0],
            [5.0, 2.0],
        )
        predictions = self._simulate_sir(x[0], x[1])
        r0 = float(x[0] / x[1]) if x[1] > 0 else math.inf
        self._store("SIR", ["beta", "gamma"], x, se, cost, message, predictions, r0)
        return self.results["SIR"]

    def fit_seir(self) -> list[EstimationResult]:
        """Fit beta, sigma and gamma of the SEIR model (contact rate fixed at r = 1)."""

        def residual(theta):
            pred = self._simulate_seir(theta[0], theta[1], theta[2])
            return np.concatenate(
                [
                    (pred["E"] - self.E_obs) / self.scale_E,
                    (pred["I"] - self.I_obs) / self.scale_I,
                    (pred["R"] - self.R_obs) / self.scale_R,
                ]
            )

        guarded = self._guarded(residual, 3 * self.I_obs.size)
        x, se, cost, message = self._fit(
            guarded,
            [[0.3, 0.2, 0.1], [0.6, 0.5, 0.2], [1.0, 0.3, 0.05]],
            [0.0, 0.01, 0.0],
            [5.0, 1.0, 2.0],
        )
        predictions = self._simulate_seir(x[0], x[1], x[2])
        r0 = float(x[0] / x[2]) if x[2] > 0 else math.inf
        self._store("SEIR", ["beta", "sigma", "gamma"], x, se, cost, message, predictions, r0)
        return self.results["SEIR"]

    def fit_all(self) -> dict:
        """Run all fits and return the results dictionary."""
        for name, fit in (("SI", self.fit_si), ("SIR", self.fit_sir), ("SEIR", self.fit_seir)):
            try:
                fit()
            except Exception as exc:  # noqa: BLE001 - keep the other fits alive
                logger.error("%s estimation failed: %s", name, exc)
        return self.results

    # ------------------------------------------------------- reporting
    def write_report(self, path) -> Path:
        """Write fitted values, standard errors, relative errors and fit diagnostics."""
        from data_management import write_lines

        lines = [
            "Parameter estimation results",
            f"Algorithm: {self.ALGORITHM}",
            f"Population N: {self.population}",
            f"Observation window: {self.days} days (integration dt={self.dt})",
            "Note: SEIR contact rate r is fixed to 1 (beta is the effective transmission rate).",
            "",
        ]
        for model, items in self.results.items():
            lines.append(f"[{model}]")
            lines.append(f"{'parameter':<12}{'fitted_value':>16}{'std_error':>14}{'relative_error':>18}")
            for item in items:
                lines.append(
                    f"{item.parameter_name:<12}{item.fitted_value:>16.6f}"
                    f"{item.estimation_error:>14.6f}{item.relative_error:>18.4%}"
                )
            info = self.fit_info.get(model, {})
            for key in ("cost", "rmse_I", "rmse_R", "rmse_E", "basic_reproduction_number"):
                if key in info:
                    lines.append(f"{key}: {info[key]:.6g}")
            lines.append(f"optimizer message: {info.get('message', '')}")
            lines.append("")
        if not self.results:
            lines.append("No parameter estimates were produced.")
        return write_lines(lines, path)
