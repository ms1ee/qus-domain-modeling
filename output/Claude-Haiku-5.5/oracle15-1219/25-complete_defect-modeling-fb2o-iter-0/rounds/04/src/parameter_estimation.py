"""Parameter estimation for the SIR and SEIR models fitted to observed Hubei data."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Sequence, Tuple, Union

import numpy as np
from scipy.optimize import least_squares, minimize

from models.seir_model import SEIRModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

ALGORITHMS = ("least_squares", "nelder-mead")
_FAILURE_RESIDUAL = 1e6


@dataclass
class EstimationResult:
    """Fitted value and standard error of one model parameter."""

    parameter_name: str
    fitted_value: float
    estimation_error: float
    converged: bool


def _as_series(values: Sequence[float], name: str) -> np.ndarray:
    arr = np.asarray(values, dtype=float).ravel()
    if arr.size < 3:
        raise ValueError(f"{name} needs at least 3 observations, got {arr.size}")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contains non-finite values")
    return arr


def _numerical_jacobian(
    fun: Callable[[np.ndarray], np.ndarray],
    x: np.ndarray,
    lower: np.ndarray,
    upper: np.ndarray,
) -> np.ndarray:
    """Central-difference Jacobian that stays inside the parameter bounds."""
    f0 = fun(x)
    jac = np.empty((f0.size, x.size))
    for j in range(x.size):
        h = 1e-6 * max(abs(x[j]), 1e-3)
        xp = x.copy()
        xm = x.copy()
        xp[j] = min(x[j] + h, upper[j])
        xm[j] = max(x[j] - h, lower[j])
        denom = xp[j] - xm[j]
        if denom <= 0:
            jac[:, j] = 0.0
        else:
            jac[:, j] = (fun(xp) - fun(xm)) / denom
    return jac


class ParameterEstimator:
    """Fits SIR or SEIR parameters to observed infectious (I) and recovered (R) series.

    Algorithms: "least_squares" (trust-region reflective) or "nelder-mead".
    Residuals are normalized per series so that I and R contribute comparably.
    """

    def __init__(
        self,
        algorithm: str = "least_squares",
        max_iterations: int = 200,
        convergence_tolerance: float = 1e-8,
    ):
        if algorithm not in ALGORITHMS:
            raise ValueError(f"algorithm must be one of {ALGORITHMS}, got {algorithm!r}")
        if int(max_iterations) <= 0:
            raise ValueError("max_iterations must be positive")
        if not 0 < float(convergence_tolerance) < 1:
            raise ValueError("convergence_tolerance must be in (0, 1)")
        self.algorithm = algorithm
        self.max_iterations = int(max_iterations)
        self.convergence_tolerance = float(convergence_tolerance)

    # ------------------------------------------------------------- public API
    def fit_sir(
        self,
        observed_i: Sequence[float],
        observed_r: Sequence[float],
        population: float,
        initial_guess: Tuple[float, float] = (0.05, 0.1),
    ) -> Dict[str, Any]:
        """Estimate beta and gamma of the SIR model."""
        obs_i = _as_series(observed_i, "observed_i")
        obs_r = _as_series(observed_r, "observed_r")
        if len(obs_i) != len(obs_r):
            raise ValueError("observed series must have equal length")
        n_days = len(obs_i) - 1
        i0 = max(float(obs_i[0]), 1.0)
        r0 = max(float(obs_r[0]), 0.0)
        s0 = float(population) - i0 - r0
        if s0 < 0:
            raise ValueError("initial infectious and recovered exceed the population")

        def simulate(p: np.ndarray) -> Dict[str, np.ndarray]:
            cfg = {"N": float(population), "beta": float(p[0]), "gamma": float(p[1]),
                   "S0": s0, "I0": i0, "R0": r0, "days": n_days, "dt": 1.0}
            out = SIRModel(cfg).run_simulation()
            return {"I": out["I"], "R": out["R"]}

        return self._fit(
            "SIR", ["beta", "gamma"], initial_guess, (1e-6, 1e-6), (5.0, 5.0),
            simulate, {"I": obs_i, "R": obs_r},
        )

    def fit_seir(
        self,
        observed_i: Sequence[float],
        observed_r: Sequence[float],
        population: float,
        initial_guess: Tuple[float, float, float] = (0.3, 0.2, 0.1),
    ) -> Dict[str, Any]:
        """Estimate beta, sigma and gamma of the SEIR model (exposed initially zero)."""
        obs_i = _as_series(observed_i, "observed_i")
        obs_r = _as_series(observed_r, "observed_r")
        if len(obs_i) != len(obs_r):
            raise ValueError("observed series must have equal length")
        n_days = len(obs_i) - 1
        i0 = max(float(obs_i[0]), 1.0)
        r0 = max(float(obs_r[0]), 0.0)
        s0 = float(population) - i0 - r0
        if s0 < 0:
            raise ValueError("initial infectious and recovered exceed the population")

        def simulate(p: np.ndarray) -> Dict[str, np.ndarray]:
            cfg = {"N": float(population), "beta": float(p[0]), "sigma": float(p[1]),
                   "gamma": float(p[2]), "S0": s0, "E0": 0.0, "I0": i0, "R0": r0,
                   "days": n_days, "dt": 1.0}
            out = SEIRModel(cfg).run_simulation()
            return {"I": out["I"], "R": out["R"]}

        return self._fit(
            "SEIR", ["beta", "sigma", "gamma"], initial_guess,
            (1e-6, 1e-3, 1e-6), (10.0, 5.0, 5.0),
            simulate, {"I": obs_i, "R": obs_r},
        )

    # ---------------------------------------------------------------- internals
    def _fit(
        self,
        model_name: str,
        names: List[str],
        x0: Sequence[float],
        lower: Sequence[float],
        upper: Sequence[float],
        simulate: Callable[[np.ndarray], Dict[str, np.ndarray]],
        observed: Mapping[str, np.ndarray],
    ) -> Dict[str, Any]:
        x0_arr = np.asarray(x0, dtype=float)
        lower_arr = np.asarray(lower, dtype=float)
        upper_arr = np.asarray(upper, dtype=float)
        n_residuals = sum(arr.size for arr in observed.values())
        tol = self.convergence_tolerance

        def residuals(p: np.ndarray) -> np.ndarray:
            try:
                sims = simulate(p)
            except (ValueError, FloatingPointError):
                return np.full(n_residuals, _FAILURE_RESIDUAL)
            parts = []
            for key, obs in observed.items():
                scale = max(float(np.max(np.abs(obs))), 1.0)
                parts.append((sims[key] - obs) / scale)
            return np.concatenate(parts)

        if self.algorithm == "least_squares":
            res = least_squares(
                residuals, x0_arr, bounds=(lower_arr, upper_arr),
                max_nfev=self.max_iterations, xtol=tol, ftol=tol, gtol=tol,
            )
            x_hat = res.x
            converged = bool(res.success)
        else:
            res = minimize(
                lambda p: float(np.sum(residuals(p) ** 2)), x0_arr,
                method="Nelder-Mead", bounds=list(zip(lower_arr, upper_arr)),
                options={"maxiter": self.max_iterations, "xatol": tol, "fatol": tol},
            )
            x_hat = np.clip(res.x, lower_arr, upper_arr)
            converged = bool(res.success)

        final_residuals = residuals(x_hat)
        dof = max(final_residuals.size - x_hat.size, 1)
        s2 = float(np.sum(final_residuals ** 2) / dof)
        try:
            jac = _numerical_jacobian(residuals, x_hat, lower_arr, upper_arr)
            cov = np.linalg.pinv(jac.T @ jac) * s2
            std_errors = np.sqrt(np.clip(np.diag(cov), 0.0, None))
        except (np.linalg.LinAlgError, ValueError):
            std_errors = np.full(x_hat.size, np.nan)

        results = [
            EstimationResult(name, float(value), float(err), converged)
            for name, value, err in zip(names, x_hat, std_errors)
        ]
        predicted = simulate(x_hat)
        rmse = float(np.sqrt(np.mean(final_residuals ** 2)))
        logger.info("%s fit finished: %s, converged=%s", model_name,
                    dict(zip(names, np.round(x_hat, 6))), converged)
        return {
            "model": model_name,
            "algorithm": self.algorithm,
            "results": results,
            "params": {name: float(v) for name, v in zip(names, x_hat)},
            "predicted": predicted,
            "rmse": rmse,
            "converged": converged,
        }


def write_parameter_estimation(path: Union[str, Path], fits: Sequence[Dict[str, Any]]) -> Path:
    """Write fitted values, standard errors and derived quantities to a text file."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Parameter estimation results", "=" * 28, ""]
    for fit in fits:
        lines.append(f"Model: {fit['model']}")
        lines.append(f"Algorithm: {fit['algorithm']}")
        lines.append(f"Converged: {fit['converged']}")
        lines.append(f"RMSE (normalized residuals): {fit['rmse']:.6f}")
        lines.append(f"{'parameter':<12}{'fitted_value':>16}{'std_error':>16}{'converged':>12}")
        for result in fit["results"]:
            lines.append(
                f"{result.parameter_name:<12}{result.fitted_value:>16.8f}"
                f"{result.estimation_error:>16.8f}{str(result.converged):>12}"
            )
        params = fit["params"]
        if fit["model"] in ("SIR", "SEIR") and params.get("gamma", 0) > 0:
            lines.append(f"Basic reproduction number R0 = beta/gamma: "
                         f"{params['beta'] / params['gamma']:.6f}")
        lines.append("")
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path
