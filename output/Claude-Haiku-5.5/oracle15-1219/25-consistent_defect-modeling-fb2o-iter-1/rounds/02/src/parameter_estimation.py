"""Parameter estimation for the SIR and SEIR models against observed data."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np
from scipy.optimize import least_squares, minimize

from models.seir_model import SEIRModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

SUPPORTED_ALGORITHMS = ("least_squares", "nelder_mead")


@dataclass
class EstimationResult:
    """A fitted parameter with its standard error."""

    parameter_name: str
    fitted_value: float
    error: float  # standard error of the fitted value


def _numerical_jacobian(fn: Callable[[np.ndarray], np.ndarray], x: np.ndarray) -> np.ndarray:
    """Forward-difference Jacobian of ``fn`` at ``x``."""
    f0 = fn(x)
    jac = np.empty((f0.size, x.size))
    for i in range(x.size):
        step = 1e-6 * max(abs(x[i]), 1e-4)
        shifted = x.copy()
        shifted[i] += step
        jac[:, i] = (fn(shifted) - f0) / step
    return jac


class ParameterEstimator:
    """Fit SIR or SEIR parameters to observed daily compartments."""

    def __init__(self, algorithm: str = "least_squares", convergence_tolerance: float = 1e-8) -> None:
        if algorithm not in SUPPORTED_ALGORITHMS:
            raise ValueError(
                f"unsupported algorithm '{algorithm}'; choose from {SUPPORTED_ALGORITHMS}"
            )
        if not convergence_tolerance > 0:
            raise ValueError("convergence_tolerance must be positive")
        self.algorithm = algorithm
        self.convergence_tolerance = float(convergence_tolerance)
        self.converged: Optional[bool] = None
        self.rmse: Optional[float] = None
        self.predicted: Dict[str, Dict[str, np.ndarray]] = {}

    # ------------------------------------------------------------------
    # generic fitting machinery
    # ------------------------------------------------------------------
    def _fit(
        self,
        residual_fn: Callable[[np.ndarray], np.ndarray],
        x0: np.ndarray,
        lower: np.ndarray,
        upper: np.ndarray,
    ) -> Tuple[np.ndarray, np.ndarray]:
        """Minimize the residuals and return (parameters, standard errors)."""
        tol = self.convergence_tolerance

        def bounded(params: np.ndarray) -> np.ndarray:
            return residual_fn(np.clip(params, lower, upper))

        if self.algorithm == "least_squares":
            solution = least_squares(
                bounded, x0, bounds=(lower, upper),
                xtol=tol, ftol=tol, gtol=tol, max_nfev=500,
            )
        else:
            solution = minimize(
                lambda p: float(np.sum(bounded(p) ** 2)),
                x0,
                method="Nelder-Mead",
                options={"xatol": tol, "fatol": tol, "maxiter": 4000, "maxfev": 4000},
            )
        x = np.clip(solution.x, lower, upper)
        self.converged = bool(solution.success)
        if not self.converged:
            logger.warning("parameter fit (%s) did not report convergence", self.algorithm)

        residual = bounded(x)
        jacobian = _numerical_jacobian(bounded, x)
        dof = max(residual.size - x.size, 1)
        sigma2 = float(residual @ residual) / dof
        covariance = sigma2 * np.linalg.pinv(jacobian.T @ jacobian)
        std_errors = np.sqrt(np.clip(np.diag(covariance), 0.0, None))
        self.rmse = float(np.sqrt(np.mean(residual ** 2)))
        return x, std_errors

    @staticmethod
    def _to_results(names: List[str], values: np.ndarray, errors: np.ndarray) -> List[EstimationResult]:
        return [
            EstimationResult(name, float(v), float(e))
            for name, v, e in zip(names, values, errors)
        ]

    # ------------------------------------------------------------------
    # public API
    # ------------------------------------------------------------------
    def estimate_sir(self, observed: dict) -> List[EstimationResult]:
        """Fit beta and gamma of the SIR model to observed I and R.

        Parameters
        ----------
        observed : dict
            Keys "N", "I", "R" (daily arrays, length >= 2).
        """
        population = float(observed["N"])
        obs_i = np.asarray(observed["I"], dtype=float)
        obs_r = np.asarray(observed["R"], dtype=float)
        days = obs_i.size - 1
        i0 = max(obs_i[0], 1.0)
        r0 = max(obs_r[0], 0.0)
        s0 = population - i0 - r0
        scale_i = max(float(np.max(np.abs(obs_i))), 1.0)
        scale_r = max(float(np.max(np.abs(obs_r))), 1.0)

        def simulate(params: np.ndarray) -> Dict[str, np.ndarray]:
            beta, gamma = params
            model = SIRModel({
                "N": population, "beta": beta, "gamma": gamma,
                "S0": s0, "I0": i0, "R0": r0, "days": days, "dt": 1.0,
            })
            output = model.run_simulation()
            return {"I": output["I"], "R": output["R"]}

        def residuals(params: np.ndarray) -> np.ndarray:
            pred = simulate(params)
            return np.concatenate([
                (pred["I"] - obs_i) / scale_i,
                (pred["R"] - obs_r) / scale_r,
            ])

        x0 = np.array([0.2, 0.1])
        lower = np.array([0.0, 0.0])
        upper = np.array([5.0, 5.0])
        x, errors = self._fit(residuals, x0, lower, upper)
        self.predicted["SIR"] = simulate(x)
        return self._to_results(["beta", "gamma"], x, errors)

    def estimate_seir(self, observed: dict) -> List[EstimationResult]:
        """Fit beta_eff (= beta * contact rate), sigma and gamma of the SEIR model.

        Parameters
        ----------
        observed : dict
            Keys "N", "E", "I", "R" (daily arrays, length >= 2).
        """
        population = float(observed["N"])
        obs_e = np.asarray(observed["E"], dtype=float)
        obs_i = np.asarray(observed["I"], dtype=float)
        obs_r = np.asarray(observed["R"], dtype=float)
        days = obs_i.size - 1
        e0 = max(obs_e[0], 0.0)
        i0 = max(obs_i[0], 1.0)
        r0 = max(obs_r[0], 0.0)
        s0 = population - e0 - i0 - r0
        scales = [max(float(np.max(np.abs(series))), 1.0) for series in (obs_e, obs_i, obs_r)]

        def simulate(params: np.ndarray) -> Dict[str, np.ndarray]:
            beta_eff, sigma, gamma = params
            model = SEIRModel({
                "N": population, "beta": beta_eff, "r": 1.0,
                "sigma": sigma, "gamma": gamma,
                "S0": s0, "E0": e0, "I0": i0, "R0": r0,
                "days": days, "dt": 1.0,
            })
            output = model.run_simulation()
            return {"E": output["E"], "I": output["I"], "R": output["R"]}

        def residuals(params: np.ndarray) -> np.ndarray:
            pred = simulate(params)
            return np.concatenate([
                (pred["E"] - obs_e) / scales[0],
                (pred["I"] - obs_i) / scales[1],
                (pred["R"] - obs_r) / scales[2],
            ])

        x0 = np.array([0.3, 0.2, 0.05])
        lower = np.array([0.0, 1e-3, 1e-3])
        upper = np.array([5.0, 2.0, 2.0])
        x, errors = self._fit(residuals, x0, lower, upper)
        self.predicted["SEIR"] = simulate(x)
        return self._to_results(["beta_eff", "sigma", "gamma"], x, errors)


def write_estimation_report(
    path: Path | str,
    estimates: Dict[str, List[EstimationResult]],
    rmse: Dict[str, float],
    notes: Optional[List[str]] = None,
) -> Path:
    """Write fitted values, standard errors and relative errors to a text file."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Parameter estimation results", "=" * 60]
    for model_label, results in estimates.items():
        lines.append(f"[{model_label}]")
        lines.append(f"{'parameter':<14}{'fitted value':>16}{'std error':>16}{'relative error %':>20}")
        for result in results:
            if result.fitted_value != 0:
                relative = abs(result.error / result.fitted_value) * 100.0
            else:
                relative = float("nan")
            lines.append(
                f"{result.parameter_name:<14}{result.fitted_value:>16.6g}"
                f"{result.error:>16.6g}{relative:>20.4g}"
            )
        lines.append(f"fit RMSE (normalized residuals): {rmse.get(model_label, float('nan')):.6g}")
        lines.append("")
    if notes:
        lines.append("Notes")
        lines.extend(notes)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target
