"""Parameter estimation for the SI, SIR and SEIR models fitted to the processed data.

Observed series I (infectious) and R (removed) are fitted in absolute counts,
scaled by the peak observed value so that both series contribute equally.
Two algorithms are available: "least_squares" (trust-region reflective) and
"nelder_mead" (simplex). Standard errors come from the Gauss-Newton
approximation using a finite-difference Jacobian at the solution.
"""

from __future__ import annotations

import logging
import math
from typing import Callable, Dict, List, Sequence

import numpy as np
import pandas as pd
from scipy.integrate import odeint
from scipy.optimize import least_squares, minimize

logger = logging.getLogger(__name__)

SUPPORTED_ALGORITHMS = ("least_squares", "nelder_mead")
PENALTY = 1e3


def _si_rhs(y, t, beta, N):
    s, i = y
    lam = beta * s * i / N
    return [-lam, lam]


def _sir_rhs(y, t, beta, gamma, N):
    s, i, _ = y
    infection = beta * s * i / N
    return [-infection, infection - gamma * i, gamma * i]


def _seir_rhs(y, t, beta, sigma, gamma, N):
    s, e, i, _ = y
    infection = beta * s * i / N
    return [-infection, infection - sigma * e, sigma * e - gamma * i, gamma * i]


def numerical_jacobian(func: Callable[[np.ndarray], np.ndarray], x: np.ndarray, rel_step: float = 1e-6) -> np.ndarray:
    """Forward-difference Jacobian of func at x."""
    x = np.asarray(x, dtype=float)
    f0 = func(x)
    jac = np.empty((f0.size, x.size))
    for j in range(x.size):
        h = rel_step * max(1.0, abs(x[j]))
        xp = x.copy()
        xp[j] += h
        jac[:, j] = (func(xp) - f0) / h
    return jac


class ParameterEstimator:
    """Fits SI, SIR and SEIR models to daily S, E, I, R data."""

    def __init__(self, algorithm: str = "least_squares", max_iterations: int = 500, tolerance: float = 1e-8) -> None:
        if algorithm not in SUPPORTED_ALGORITHMS:
            raise ValueError(f"unsupported algorithm {algorithm!r}; choose from {SUPPORTED_ALGORITHMS}")
        if max_iterations <= 0:
            raise ValueError("max_iterations must be positive")
        if tolerance <= 0:
            raise ValueError("tolerance must be positive")
        self.algorithm = algorithm
        self.max_iterations = int(max_iterations)
        self.tolerance = float(tolerance)

    # ------------------------------------------------------------ helpers
    @staticmethod
    def _observations(data: pd.DataFrame):
        required = ("S", "E", "I", "R")
        missing = [c for c in required if c not in data.columns]
        if missing:
            raise ValueError(f"processed data lacks columns {missing}")
        if len(data) < 5:
            raise ValueError("at least 5 daily observations are required")
        obs = {c: data[c].to_numpy(dtype=float) for c in required}
        population = float(np.mean(obs["S"] + obs["E"] + obs["I"] + obs["R"]))
        if not np.isfinite(population) or population <= 0:
            raise ValueError("population inferred from data is not positive")
        t = np.arange(len(data), dtype=float)
        return obs, population, t

    def _optimise(self, residual, starts: Sequence[Sequence[float]], lower: np.ndarray, upper: np.ndarray):
        best_x, best_cost, last_error = None, math.inf, ""
        for start in starts:
            x0 = np.clip(np.asarray(start, dtype=float), lower, upper)
            try:
                if self.algorithm == "least_squares":
                    res = least_squares(
                        residual,
                        x0,
                        bounds=(lower, upper),
                        max_nfev=self.max_iterations,
                        ftol=self.tolerance,
                        xtol=self.tolerance,
                        gtol=self.tolerance,
                    )
                    x = np.clip(res.x, lower, upper)
                else:
                    res = minimize(
                        lambda p: float(np.sum(residual(np.clip(p, lower, upper)) ** 2)),
                        x0,
                        method="Nelder-Mead",
                        options={"maxiter": self.max_iterations, "xatol": self.tolerance, "fatol": self.tolerance},
                    )
                    x = np.clip(res.x, lower, upper)
                cost = float(np.sum(residual(x) ** 2))
            except Exception as exc:  # numerical failure of one start is not fatal
                last_error = str(exc)
                continue
            if np.isfinite(cost) and cost < best_cost:
                best_x, best_cost = x, cost
        if best_x is None:
            raise RuntimeError(f"parameter estimation failed: {last_error or 'no valid start'}")
        return best_x, best_cost

    @staticmethod
    def _standard_errors(residual, x: np.ndarray, cost: float) -> np.ndarray:
        m = residual(x).size
        p = x.size
        dof = max(m - p, 1)
        sigma2 = cost / dof
        try:
            jac = numerical_jacobian(residual, x)
            cov = np.linalg.pinv(jac.T @ jac) * sigma2
            return np.sqrt(np.clip(np.diag(cov), 0.0, None))
        except (np.linalg.LinAlgError, ValueError):
            return np.full(p, np.nan)

    def _fit(self, name, param_names, starts, lower, upper, simulate, observed, scales) -> dict:
        lower = np.asarray(lower, dtype=float)
        upper = np.asarray(upper, dtype=float)
        n_total = sum(len(observed[k]) for k in scales)

        def residual(p: np.ndarray) -> np.ndarray:
            sim = simulate(p)
            if any(not np.all(np.isfinite(sim[k])) for k in scales):
                return np.full(n_total, PENALTY)
            return np.concatenate([(sim[k] - observed[k]) / scales[k] for k in scales])

        x, cost = self._optimise(residual, starts, lower, upper)
        fitted = simulate(x)
        se = self._standard_errors(residual, x, cost)
        params = {p: float(v) for p, v in zip(param_names, x)}
        std_errors = {p: float(v) for p, v in zip(param_names, se)}
        relative = {
            p: (abs(std_errors[p] / params[p]) * 100.0 if params[p] != 0 else math.nan) for p in param_names
        }
        rmse = {k: float(np.sqrt(np.mean((fitted[k] - observed[k]) ** 2))) for k in scales}
        return {
            "model": name,
            "success": True,
            "message": "",
            "parameters": params,
            "standard_errors": std_errors,
            "relative_errors_pct": relative,
            "rmse": rmse,
            "predictions": {k: np.asarray(fitted[k], dtype=float) for k in scales},
            "observed": {k: observed[k] for k in scales},
            "cost": float(cost),
            "basic_reproduction_number": None,
        }

    # ------------------------------------------------------------ models
    def fit_si(self, data: pd.DataFrame) -> dict:
        """Fit the SI model; the single parameter is the effective rate beta*r."""
        obs, population, t = self._observations(data)
        i0 = max(obs["I"][0] + obs["E"][0], 1.0)
        y0 = [population - i0, i0]
        scale_i = max(float(np.max(obs["I"])), 1.0)

        def simulate(p):
            sol = odeint(_si_rhs, y0, t, args=(p[0], population))
            return {"I": sol[:, 1]}

        return self._fit(
            "SI",
            ["beta_eff"],
            starts=[[0.1], [0.05], [0.3]],
            lower=[0.0],
            upper=[10.0],
            simulate=simulate,
            observed={"I": obs["I"]},
            scales={"I": scale_i},
        )

    def fit_sir(self, data: pd.DataFrame) -> dict:
        """Fit beta and gamma of the SIR model to infectious and removed counts."""
        obs, population, t = self._observations(data)
        y0 = [obs["S"][0], obs["I"][0] + obs["E"][0], obs["R"][0]]
        scales = {"I": max(float(np.max(obs["I"])), 1.0), "R": max(float(np.max(obs["R"])), 1.0)}

        def simulate(p):
            sol = odeint(_sir_rhs, y0, t, args=(p[0], p[1], population))
            return {"I": sol[:, 1], "R": sol[:, 2]}

        result = self._fit(
            "SIR",
            ["beta", "gamma"],
            starts=[[0.3, 0.1], [0.1, 0.05], [0.8, 0.3]],
            lower=[0.0, 1e-6],
            upper=[10.0, 10.0],
            simulate=simulate,
            observed={"I": obs["I"], "R": obs["R"]},
            scales=scales,
        )
        beta, gamma = result["parameters"]["beta"], result["parameters"]["gamma"]
        result["basic_reproduction_number"] = beta / gamma if gamma > 0 else math.inf
        return result

    def fit_seir(self, data: pd.DataFrame) -> dict:
        """Fit beta, sigma and gamma (contact rate absorbed into beta) of the SEIR model."""
        obs, population, t = self._observations(data)
        y0 = [obs["S"][0], obs["E"][0], obs["I"][0], obs["R"][0]]
        scales = {"I": max(float(np.max(obs["I"])), 1.0), "R": max(float(np.max(obs["R"])), 1.0)}

        def simulate(p):
            sol = odeint(_seir_rhs, y0, t, args=(p[0], p[1], p[2], population))
            return {"I": sol[:, 2], "R": sol[:, 3]}

        result = self._fit(
            "SEIR",
            ["beta", "sigma", "gamma"],
            starts=[[0.3, 0.1, 0.1], [0.5, 0.2, 0.05], [0.2, 0.05, 0.1]],
            lower=[0.0, 1e-6, 1e-6],
            upper=[10.0, 10.0, 10.0],
            simulate=simulate,
            observed={"I": obs["I"], "R": obs["R"]},
            scales=scales,
        )
        beta, gamma = result["parameters"]["beta"], result["parameters"]["gamma"]
        result["basic_reproduction_number"] = beta / gamma if gamma > 0 else math.inf
        return result

    def fit_all(self, data: pd.DataFrame) -> Dict[str, dict]:
        """Fit SI, SIR and SEIR. Failures are recorded in the result, not raised."""
        results: Dict[str, dict] = {}
        for name, fn in (("SI", self.fit_si), ("SIR", self.fit_sir), ("SEIR", self.fit_seir)):
            try:
                results[name] = fn(data)
            except Exception as exc:
                logger.error("fitting %s failed: %s", name, exc)
                results[name] = {
                    "model": name,
                    "success": False,
                    "message": str(exc),
                    "parameters": {},
                    "standard_errors": {},
                    "relative_errors_pct": {},
                    "rmse": {},
                    "predictions": {},
                    "observed": {},
                    "basic_reproduction_number": None,
                }
        return results


def write_estimation_report(results: Dict[str, dict], path: str, algorithm: str = "least_squares") -> str:
    """Write fitted values, standard errors and relative errors to a text file."""
    import os

    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    lines = ["Parameter estimation results", f"Algorithm: {algorithm}", ""]
    for name, res in results.items():
        lines.append(f"Model: {name}")
        if not res.get("success"):
            lines.append(f"  FAILED: {res.get('message', '')}")
            lines.append("")
            continue
        lines.append("  parameter      fitted_value     std_error  relative_error_%")
        for param, value in res["parameters"].items():
            se = res["standard_errors"].get(param, math.nan)
            rel = res["relative_errors_pct"].get(param, math.nan)
            lines.append(f"  {param:<12s} {value:>14.6g} {se:>13.6g} {rel:>17.4g}")
        r0 = res.get("basic_reproduction_number")
        if r0 is not None:
            lines.append(f"  basic_reproduction_number (beta/gamma): {r0:.4f}")
        for key, value in res["rmse"].items():
            lines.append(f"  RMSE_{key}: {value:.4f}")
        lines.append("")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    return str(path)
