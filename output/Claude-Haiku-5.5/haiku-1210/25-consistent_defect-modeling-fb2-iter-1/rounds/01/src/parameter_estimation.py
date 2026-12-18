"""Parameter estimation for SIR and SEIR models fitted to processed data.

Observations used: active infections I(t) and removed individuals R(t).
Fitting uses non-linear least squares (trust-region reflective) with multiple
starting points; standard errors come from the Jacobian at the optimum.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.integrate import odeint
from scipy.optimize import least_squares

logger = logging.getLogger(__name__)


@dataclass
class ParameterEstimate:
    """A fitted parameter with its standard error."""

    parameterName: str
    value: float
    error: float


@dataclass
class _FitDetails:
    cost: float = 0.0
    rmse_I: float = 0.0
    rmse_R: float = 0.0
    n_observations: int = 0
    initial_state: list = field(default_factory=list)


class ParameterEstimator:
    """Fits SIR and SEIR parameters to the processed COVID-19 series."""

    SIR_STARTS = [(0.1, 0.05), (0.3, 0.1), (0.6, 0.2)]
    SEIR_STARTS = [(0.3, 0.2, 0.1), (0.6, 0.3, 0.05), (0.2, 0.1, 0.2)]

    def __init__(self, population: float, method: str = "least_squares"):
        if method != "least_squares":
            raise ValueError(f"unsupported estimation method '{method}'")
        self.population = float(population)
        self.method = method
        self.results = {}
        self.details = {}

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _column(processed: pd.DataFrame, name: str) -> np.ndarray:
        if name not in processed.columns:
            raise ValueError(f"processed data lacks column '{name}'")
        values = processed[name].to_numpy(dtype=float)
        if values.size < 3:
            raise ValueError("at least three observations are required for fitting")
        return values

    @staticmethod
    def _multi_start_fit(residual_fn, starts, lower, upper):
        best = None
        for start in starts:
            try:
                res = least_squares(residual_fn, np.asarray(start, dtype=float),
                                    bounds=(lower, upper), method="trf", max_nfev=2000)
            except (ValueError, FloatingPointError, np.linalg.LinAlgError) as exc:
                logger.warning("fit from start %s failed: %s", start, exc)
                continue
            if best is None or res.cost < best.cost:
                best = res
        if best is None:
            raise RuntimeError("parameter fitting did not converge from any starting point")
        return best

    @staticmethod
    def _standard_errors(res) -> np.ndarray:
        m, p = res.fun.size, res.x.size
        dof = max(m - p, 1)
        sigma2 = 2.0 * res.cost / dof
        cov = np.linalg.pinv(res.jac.T @ res.jac) * sigma2
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))

    # ------------------------------------------------------------------- SIR
    @staticmethod
    def _simulate_sir(params, y0, t, n_eff):
        beta, gamma = params

        def rhs(y, _t):
            S, I, R = y
            new = beta * S * I / n_eff
            return [-new, new - gamma * I, gamma * I]

        return odeint(rhs, y0, t)

    def fit_sir(self, processed: pd.DataFrame) -> list:
        """Fit beta and gamma of the SIR model; returns ParameterEstimate list."""
        S = self._column(processed, "S")
        I_obs = self._column(processed, "I")
        R_obs = self._column(processed, "R")
        t = np.arange(len(I_obs), dtype=float)
        y0 = [S[0], I_obs[0], R_obs[0]]
        n_eff = float(sum(y0))
        scale_i = max(float(np.max(np.abs(I_obs))), 1.0)
        scale_r = max(float(np.max(np.abs(R_obs))), 1.0)

        def residuals(p):
            sol = self._simulate_sir(p, y0, t, n_eff)
            res = np.concatenate([(sol[:, 1] - I_obs) / scale_i,
                                  (sol[:, 2] - R_obs) / scale_r])
            return np.nan_to_num(res, nan=1e3, posinf=1e3, neginf=-1e3)

        fit = self._multi_start_fit(residuals, self.SIR_STARTS,
                                    lower=[0.0, 0.0], upper=[5.0, 5.0])
        errors = self._standard_errors(fit)
        sol = self._simulate_sir(fit.x, y0, t, n_eff)
        self.details["SIR"] = _FitDetails(
            cost=float(fit.cost),
            rmse_I=float(np.sqrt(np.mean((sol[:, 1] - I_obs) ** 2))),
            rmse_R=float(np.sqrt(np.mean((sol[:, 2] - R_obs) ** 2))),
            n_observations=int(len(t)),
            initial_state=[float(v) for v in y0],
        )
        estimates = [ParameterEstimate("beta", float(fit.x[0]), float(errors[0])),
                     ParameterEstimate("gamma", float(fit.x[1]), float(errors[1]))]
        self.results["SIR"] = estimates
        return estimates

    # ------------------------------------------------------------------ SEIR
    @staticmethod
    def _simulate_seir(params, y0, t, n_eff):
        beta, sigma, gamma = params

        def rhs(y, _t):
            S, E, I, R = y
            new = beta * S * I / n_eff
            return [-new, new - sigma * E, sigma * E - gamma * I, gamma * I]

        return odeint(rhs, y0, t)

    def fit_seir(self, processed: pd.DataFrame) -> list:
        """Fit beta (effective, i.e. beta*r), sigma and gamma of the SEIR model."""
        S = self._column(processed, "S")
        E = self._column(processed, "E")
        I_obs = self._column(processed, "I")
        R_obs = self._column(processed, "R")
        t = np.arange(len(I_obs), dtype=float)
        y0 = [S[0], E[0], I_obs[0], R_obs[0]]
        n_eff = float(sum(y0))
        scale_i = max(float(np.max(np.abs(I_obs))), 1.0)
        scale_r = max(float(np.max(np.abs(R_obs))), 1.0)

        def residuals(p):
            sol = self._simulate_seir(p, y0, t, n_eff)
            res = np.concatenate([(sol[:, 2] - I_obs) / scale_i,
                                  (sol[:, 3] - R_obs) / scale_r])
            return np.nan_to_num(res, nan=1e3, posinf=1e3, neginf=-1e3)

        fit = self._multi_start_fit(residuals, self.SEIR_STARTS,
                                    lower=[0.0, 0.0, 0.0], upper=[5.0, 5.0, 5.0])
        errors = self._standard_errors(fit)
        sol = self._simulate_seir(fit.x, y0, t, n_eff)
        self.details["SEIR"] = _FitDetails(
            cost=float(fit.cost),
            rmse_I=float(np.sqrt(np.mean((sol[:, 2] - I_obs) ** 2))),
            rmse_R=float(np.sqrt(np.mean((sol[:, 3] - R_obs) ** 2))),
            n_observations=int(len(t)),
            initial_state=[float(v) for v in y0],
        )
        estimates = [ParameterEstimate("beta", float(fit.x[0]), float(errors[0])),
                     ParameterEstimate("sigma", float(fit.x[1]), float(errors[1])),
                     ParameterEstimate("gamma", float(fit.x[2]), float(errors[2]))]
        self.results["SEIR"] = estimates
        return estimates

    # ---------------------------------------------------------------- report
    def write_report(self, path) -> str:
        """Write output/results/parameter_estimation.txt with values and errors."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = [
            "Parameter Estimation Results",
            "=" * 60,
            f"Method: {self.method} (multi-start, trust-region reflective)",
            f"Population N: {self.population:.0f}",
            "Observations: active infections I(t) and removed R(t) = deaths + recovered",
            "Error column: standard error from the Jacobian at the optimum",
            "",
        ]
        for name in ("SIR", "SEIR"):
            if name not in self.results:
                continue
            lines.append(f"[{name}]")
            lines.append(f"{'parameter':<12}{'value':>16}{'std_error':>16}")
            for est in self.results[name]:
                lines.append(f"{est.parameterName:<12}{est.value:>16.6g}{est.error:>16.6g}")
            values = {e.parameterName: e.value for e in self.results[name]}
            if name == "SIR" and values.get("gamma", 0) > 0:
                lines.append(f"R0 = beta/gamma      {values['beta'] / values['gamma']:.6g}")
            if name == "SEIR" and values.get("gamma", 0) > 0:
                lines.append(f"R0 = beta/gamma      {values['beta'] / values['gamma']:.6g}"
                             "  (beta is the effective beta*r)")
            info = self.details.get(name)
            if info is not None:
                lines.append(f"cost                 {info.cost:.6g}")
                lines.append(f"RMSE(I)              {info.rmse_I:.6g}")
                lines.append(f"RMSE(R)              {info.rmse_R:.6g}")
                lines.append(f"observations         {info.n_observations}")
            lines.append("")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
        return str(path)
