"""Least-squares parameter estimation for SIR and SEIR models from observed data."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares


@dataclass
class EstimationResult:
    """Fitted parameters, their standard errors and fit quality measures."""

    model_name: str
    fitted_parameters: Dict[str, float]
    standard_errors: Dict[str, float]
    estimation_error: float
    relative_error: float
    success: bool
    message: str
    predicted: Dict[str, np.ndarray] = field(default_factory=dict)


class ParameterEstimator:
    """Fits SIR and SEIR parameters to active infectious (I) and removed (R) series."""

    SUPPORTED_METHODS = ("trf", "dogbox")

    def __init__(self, method: str = "trf", tolerance: float = 1e-8):
        if method not in self.SUPPORTED_METHODS:
            raise ValueError(f"unsupported estimation method {method!r}; "
                             f"choose from {self.SUPPORTED_METHODS}")
        if not tolerance > 0:
            raise ValueError("tolerance must be positive")
        self.method = method
        self.tolerance = float(tolerance)

    @staticmethod
    def _prepare(observed_i: Sequence[float], observed_r: Sequence[float],
                 population: float) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        i_obs = np.asarray(observed_i, dtype=float).ravel()
        r_obs = np.asarray(observed_r, dtype=float).ravel()
        if i_obs.size != r_obs.size or i_obs.size < 3:
            raise ValueError("observed series must have equal lengths of at least 3 points")
        if not (np.all(np.isfinite(i_obs)) and np.all(np.isfinite(r_obs))):
            raise ValueError("observed series contain non-finite values")
        if population <= 0:
            raise ValueError("population must be positive")
        return i_obs, r_obs, np.arange(i_obs.size, dtype=float)

    def _least_squares(self, residual, starts, lower, upper):
        """Run a bounded least-squares fit from several starting points."""
        best = None
        for x0 in starts:
            try:
                res = least_squares(residual, np.asarray(x0, dtype=float),
                                    bounds=(lower, upper), method=self.method,
                                    ftol=self.tolerance, xtol=self.tolerance,
                                    gtol=self.tolerance, max_nfev=5000)
            except (ValueError, RuntimeError):
                continue
            if best is None or res.cost < best.cost:
                best = res
        if best is None:
            raise RuntimeError("parameter estimation failed for all starting points")
        return best

    @staticmethod
    def _standard_errors(res) -> np.ndarray:
        """Approximate standard errors from the Jacobian at the solution."""
        jac = res.jac
        m, n = jac.shape
        dof = max(m - n, 1)
        s2 = 2.0 * res.cost / dof
        try:
            cov = s2 * np.linalg.pinv(jac.T @ jac)
            return np.sqrt(np.clip(np.diag(cov), 0.0, None))
        except np.linalg.LinAlgError:
            return np.full(n, np.nan)

    @staticmethod
    def _simulate_sir(params, population, i0, r0, t):
        beta, gamma = params
        s0 = population - i0 - r0

        def rhs(_t, y):
            s, i_val, _r = y
            infection = beta * s * i_val / population
            return [-infection, infection - gamma * i_val, gamma * i_val]

        sol = solve_ivp(rhs, (t[0], t[-1]), [s0, i0, r0], t_eval=t,
                        rtol=1e-6, atol=1e-3)
        if not sol.success or sol.y.shape[1] != t.size:
            return None
        return sol.y

    @staticmethod
    def _simulate_seir(params, population, e0, i0, r0, t):
        beta, sigma, gamma = params
        s0 = population - e0 - i0 - r0

        def rhs(_t, y):
            s, e, i_val, _r = y
            infection = beta * s * i_val / population
            return [-infection, infection - sigma * e,
                    sigma * e - gamma * i_val, gamma * i_val]

        sol = solve_ivp(rhs, (t[0], t[-1]), [s0, e0, i0, r0], t_eval=t,
                        rtol=1e-6, atol=1e-3)
        if not sol.success or sol.y.shape[1] != t.size:
            return None
        return sol.y

    @staticmethod
    def _fit_errors(i_obs, r_obs, sim) -> Tuple[float, float]:
        if sim is None:
            return float("nan"), float("nan")
        sq = np.concatenate([(sim[1] - i_obs) ** 2, (sim[2] - r_obs) ** 2])
        rmse = float(np.sqrt(np.mean(sq)))
        relative = rmse / max(float(np.mean(np.abs(i_obs))), 1.0)
        return rmse, relative

    def fit_sir(self, observed_I, observed_R, population: float) -> EstimationResult:
        """Estimate beta and gamma of the SIR model."""
        i_obs, r_obs, t = self._prepare(observed_I, observed_R, population)
        n = float(population)
        i0 = max(float(i_obs[0]), 1.0)
        r0 = max(float(r_obs[0]), 0.0)
        scale_i = max(float(np.max(np.abs(i_obs))), 1.0)
        scale_r = max(float(np.max(np.abs(r_obs))), 1.0)

        def residual(params):
            sim = self._simulate_sir(params, n, i0, r0, t)
            if sim is None:
                return np.full(2 * t.size, 1e3)
            return np.concatenate([(sim[1] - i_obs) / scale_i, (sim[2] - r_obs) / scale_r])

        res = self._least_squares(residual,
                                  [(0.1, 0.05), (0.3, 0.1), (0.6, 0.2)],
                                  [1e-6, 1e-6], [5.0, 5.0])
        beta, gamma = float(res.x[0]), float(res.x[1])
        sim = self._simulate_sir(res.x, n, i0, r0, t)
        rmse, relative = self._fit_errors(i_obs, r_obs, sim)
        se = self._standard_errors(res)
        predicted = ({"I": sim[1], "R": sim[2]} if sim is not None
                     else {"I": np.full(t.size, np.nan), "R": np.full(t.size, np.nan)})
        return EstimationResult(
            model_name="SIR",
            fitted_parameters={"beta": beta, "gamma": gamma, "R0": beta / gamma},
            standard_errors={"beta": float(se[0]), "gamma": float(se[1])},
            estimation_error=rmse,
            relative_error=relative,
            success=bool(res.success),
            message=str(res.message),
            predicted=predicted,
        )

    def fit_seir(self, observed_I, observed_R, initial_exposed: float,
                 population: float) -> EstimationResult:
        """Estimate beta, sigma and gamma of the SEIR model (E0 supplied)."""
        i_obs, r_obs, t = self._prepare(observed_I, observed_R, population)
        n = float(population)
        e0 = max(float(initial_exposed), 0.0)
        i0 = max(float(i_obs[0]), 1.0)
        r0 = max(float(r_obs[0]), 0.0)
        scale_i = max(float(np.max(np.abs(i_obs))), 1.0)
        scale_r = max(float(np.max(np.abs(r_obs))), 1.0)

        def residual(params):
            sim = self._simulate_seir(params, n, e0, i0, r0, t)
            if sim is None:
                return np.full(2 * t.size, 1e3)
            return np.concatenate([(sim[2] - i_obs) / scale_i, (sim[3] - r_obs) / scale_r])

        res = self._least_squares(
            residual,
            [(0.3, 0.2, 0.1), (0.6, 0.2, 0.1), (0.2, 0.1, 0.05)],
            [1e-6, 1e-3, 1e-3], [5.0, 2.0, 2.0])
        beta, sigma, gamma = (float(v) for v in res.x)
        sim = self._simulate_seir(res.x, n, e0, i0, r0, t)
        rmse, relative = self._fit_errors(i_obs, r_obs, None if sim is None else
                                          np.vstack([sim[0:1], sim[2:3], sim[3:4]]))
        if sim is not None:
            rmse, relative = self._fit_errors(i_obs, r_obs,
                                              np.vstack([sim[0:1], sim[2:3], sim[3:4]]))
        se = self._standard_errors(res)
        predicted = ({"I": sim[2], "R": sim[3]} if sim is not None
                     else {"I": np.full(t.size, np.nan), "R": np.full(t.size, np.nan)})
        return EstimationResult(
            model_name="SEIR",
            fitted_parameters={"beta": beta, "sigma": sigma, "gamma": gamma,
                               "R0": beta / gamma},
            standard_errors={"beta": float(se[0]), "sigma": float(se[1]),
                             "gamma": float(se[2])},
            estimation_error=rmse,
            relative_error=relative,
            success=bool(res.success),
            message=str(res.message),
            predicted=predicted,
        )


def write_estimation_report(path, population: float,
                            results: List[EstimationResult]) -> Path:
    """Write fitted parameters, standard errors and fit errors to a text file."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "PARAMETER ESTIMATION RESULTS",
        "=" * 60,
        f"Population N = {population:,.0f}",
        "Observations: active infectious I(t) and cumulative removed R(t) (Hubei data)",
        "",
    ]
    for result in results:
        lines.append(f"Model: {result.model_name}")
        lines.append(f"  Optimizer success: {result.success} ({result.message})")
        for name, value in result.fitted_parameters.items():
            se = result.standard_errors.get(name, float("nan"))
            lines.append(f"  {name:<6s} = {value:.6f}   (standard error {se:.6f})")
        lines.append(f"  Estimation error (RMSE) = {result.estimation_error:.4f}")
        lines.append(f"  Relative error (RMSE / mean I) = {result.relative_error:.4%}")
        lines.append("")
    file_path.write_text("\n".join(lines), encoding="utf-8")
    return file_path
