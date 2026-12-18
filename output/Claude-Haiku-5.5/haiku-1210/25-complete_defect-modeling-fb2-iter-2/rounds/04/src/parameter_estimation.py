"""Parameter estimation for the SI, SIR and SEIR models (PRD 2.2).

Two optimisation algorithms are supported: "least_squares" (trust-region
reflective, default) and "nelder-mead". Standard errors come from the
Gauss-Newton covariance approximation evaluated at the optimum.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Sequence

import numpy as np
import pandas as pd
from scipy.optimize import least_squares, minimize

from models._common import check_number
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

FIT_DT = 0.5
PENALTY = 1e3


@dataclass
class Parameter:
    """A fitted parameter with its standard error."""

    name: str
    value: float
    standard_error: float


@dataclass
class EstimationResult:
    """Outcome of fitting one model to the observed data."""

    model_name: str
    parameters: List[Parameter]
    rss: float
    rmse: float
    success: bool
    algorithm: str
    n_observations: int
    predicted: Dict[str, np.ndarray] = field(default_factory=dict)


def params_as_dict(result: EstimationResult) -> Dict[str, float]:
    """Return the fitted parameter values as a name -> value mapping."""
    return {p.name: p.value for p in result.parameters}


class ParameterEstimator:
    """Fits SI, SIR and SEIR models to the preprocessed Hubei data."""

    SUPPORTED_ALGORITHMS = ("least_squares", "nelder-mead")

    def __init__(self, algorithm: str = "least_squares", convergence_tolerance: float = 1e-8) -> None:
        if algorithm not in self.SUPPORTED_ALGORITHMS:
            raise ValueError(
                f"unsupported algorithm {algorithm!r}; choose from {self.SUPPORTED_ALGORITHMS}"
            )
        self.algorithm = algorithm
        self.convergence_tolerance = check_number(
            "convergence_tolerance", convergence_tolerance, positive=True
        )

    # ------------------------------------------------------------------ data
    @staticmethod
    def _extract_observations(data: pd.DataFrame) -> Dict[str, np.ndarray]:
        """Pull the observed series out of the processed DataFrame."""
        required = ("cumulative_confirmed", "E", "I", "R")
        missing = [name for name in required if name not in data.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")
        if len(data) < 3:
            raise ValueError("at least 3 observations are required for estimation")
        arrays = {name: data[name].to_numpy(dtype=float) for name in required}
        for name, values in arrays.items():
            if not np.all(np.isfinite(values)):
                raise ValueError(f"observed series {name} contains non-finite values")
        return arrays

    def estimate_all(self, data: pd.DataFrame, population: int) -> Dict[str, EstimationResult]:
        """Fit the SI, SIR and SEIR models and return the results by model name."""
        observations = self._extract_observations(data)
        n_population = int(population)
        if n_population <= 0:
            raise ValueError("population must be > 0")
        return {
            "SI": self.fit_si(observations, n_population),
            "SIR": self.fit_sir(observations, n_population),
            "SEIR": self.fit_seir(observations, n_population),
        }

    # ---------------------------------------------------------------- models
    def fit_si(self, obs: Mapping[str, np.ndarray], population: int) -> EstimationResult:
        """Fit the effective transmission rate of the SI model to cumulative cases."""
        cumulative = obs["cumulative_confirmed"]
        days = len(cumulative) - 1
        i0 = max(int(round(cumulative[0])), 1)
        if i0 >= population:
            raise ValueError("initial infectious count exceeds population")
        scale = max(float(cumulative.max()), 1.0)

        def predict(x: Sequence[float]) -> Dict[str, np.ndarray]:
            model = SIModel(
                {
                    "N": population,
                    "beta": float(x[0]),
                    "r": 1.0,
                    "S0": population - i0,
                    "I0": i0,
                    "days": days,
                    "dt": FIT_DT,
                }
            )
            return {"cumulative": model.run_simulation()["I"]}

        def residual(x: Sequence[float]) -> np.ndarray:
            return (predict(x)["cumulative"] - cumulative) / scale

        return self._fit(
            "SI",
            ["beta_effective"],
            [0.3],
            [1e-6],
            [10.0],
            residual,
            predict,
            len(cumulative),
        )

    def fit_sir(self, obs: Mapping[str, np.ndarray], population: int) -> EstimationResult:
        """Fit beta and gamma of the SIR model to the active and removed series."""
        infectious = obs["I"]
        recovered = obs["R"]
        days = len(infectious) - 1
        i0 = max(int(round(infectious[0])), 1)
        r0 = max(int(round(recovered[0])), 0)
        s0 = population - i0 - r0
        if s0 < 0:
            raise ValueError("initial compartments exceed population")
        scale_i = max(float(infectious.max()), 1.0)
        scale_r = max(float(recovered.max()), 1.0)

        def predict(x: Sequence[float]) -> Dict[str, np.ndarray]:
            model = SIRModel(
                {
                    "N": population,
                    "beta": float(x[0]),
                    "gamma": float(x[1]),
                    "S0": s0,
                    "I0": i0,
                    "R0": r0,
                    "days": days,
                    "dt": FIT_DT,
                }
            )
            res = model.run_simulation()
            return {
                "I": res["I"],
                "R": res["R"],
                "cumulative": res["I"] + res["R"],
            }

        def residual(x: Sequence[float]) -> np.ndarray:
            pred = predict(x)
            return np.concatenate(
                ((pred["I"] - infectious) / scale_i, (pred["R"] - recovered) / scale_r)
            )

        return self._fit(
            "SIR",
            ["beta", "gamma"],
            [0.3, 0.1],
            [1e-6, 1e-6],
            [5.0, 5.0],
            residual,
            predict,
            2 * len(infectious),
        )

    def fit_seir(self, obs: Mapping[str, np.ndarray], population: int) -> EstimationResult:
        """Fit beta, sigma and gamma of the SEIR model (I and R observations)."""
        infectious = obs["I"]
        recovered = obs["R"]
        days = len(infectious) - 1
        e0 = max(int(round(obs["E"][0])), 0)
        i0 = max(int(round(infectious[0])), 1)
        r0 = max(int(round(recovered[0])), 0)
        s0 = population - e0 - i0 - r0
        if s0 < 0:
            raise ValueError("initial compartments exceed population")
        scale_i = max(float(infectious.max()), 1.0)
        scale_r = max(float(recovered.max()), 1.0)

        def predict(x: Sequence[float]) -> Dict[str, np.ndarray]:
            model = SEIRModel(
                {
                    "N": population,
                    "beta": float(x[0]),
                    "sigma": float(x[1]),
                    "gamma": float(x[2]),
                    "S0": s0,
                    "E0": e0,
                    "I0": i0,
                    "R0": r0,
                    "days": days,
                    "dt": FIT_DT,
                }
            )
            res = model.run_simulation()
            return {
                "I": res["I"],
                "R": res["R"],
                "E": res["E"],
                "S": res["S"],
                "cumulative": res["I"] + res["R"],
            }

        def residual(x: Sequence[float]) -> np.ndarray:
            pred = predict(x)
            return np.concatenate(
                ((pred["I"] - infectious) / scale_i, (pred["R"] - recovered) / scale_r)
            )

        return self._fit(
            "SEIR",
            ["beta", "sigma", "gamma"],
            [0.3, 0.2, 0.1],
            [1e-6, 1e-3, 1e-6],
            [5.0, 5.0, 5.0],
            residual,
            predict,
            2 * len(infectious),
        )

    # ------------------------------------------------------------- optimiser
    @staticmethod
    def _guarded(residual: Callable[[np.ndarray], np.ndarray], n_obs: int) -> Callable:
        """Wrap a residual so failed simulations give a large penalty instead of crashing."""

        def wrapped(x: np.ndarray) -> np.ndarray:
            try:
                values = np.asarray(residual(x), dtype=float)
            except (ValueError, RuntimeError, FloatingPointError):
                return np.full(n_obs, PENALTY)
            if values.shape != (n_obs,) or not np.all(np.isfinite(values)):
                return np.full(n_obs, PENALTY)
            return values

        return wrapped

    @staticmethod
    def _standard_errors(residual: Callable, x: np.ndarray) -> np.ndarray:
        """Standard errors from the finite-difference Jacobian at x."""
        base = residual(x)
        n_res, n_par = base.size, x.size
        jacobian = np.zeros((n_res, n_par))
        for j in range(n_par):
            step = 1e-4 * max(abs(x[j]), 1e-4)
            x_plus = x.copy()
            x_minus = x.copy()
            x_plus[j] += step
            x_minus[j] -= step
            jacobian[:, j] = (residual(x_plus) - residual(x_minus)) / (2.0 * step)
        dof = max(n_res - n_par, 1)
        variance = float(base @ base) / dof
        normal = jacobian.T @ jacobian
        try:
            covariance = variance * np.linalg.inv(normal)
        except np.linalg.LinAlgError:
            covariance = variance * np.linalg.pinv(normal)
        return np.sqrt(np.clip(np.diag(covariance), 0.0, None))

    def _fit(
        self,
        model_name: str,
        names: Sequence[str],
        x0: Sequence[float],
        lower: Sequence[float],
        upper: Sequence[float],
        residual: Callable[[np.ndarray], np.ndarray],
        predict: Callable[[np.ndarray], Dict[str, np.ndarray]],
        n_obs: int,
    ) -> EstimationResult:
        """Run the chosen optimiser and assemble an EstimationResult."""
        start = np.asarray(x0, dtype=float)
        lo = np.asarray(lower, dtype=float)
        hi = np.asarray(upper, dtype=float)
        safe = self._guarded(residual, n_obs)
        tol = self.convergence_tolerance

        if self.algorithm == "least_squares":
            optimum = least_squares(
                safe,
                start,
                bounds=(lo, hi),
                xtol=tol,
                ftol=tol,
                gtol=tol,
                diff_step=1e-4,
                max_nfev=500,
            )
            solution, success = optimum.x, bool(optimum.success)
        else:
            def objective(x: np.ndarray) -> float:
                values = safe(x)
                return float(values @ values)

            optimum = minimize(
                objective,
                start,
                method="Nelder-Mead",
                bounds=list(zip(lo, hi)),
                options={"xatol": tol, "fatol": tol, "maxiter": 2000},
            )
            solution, success = optimum.x, bool(optimum.success)

        solution = np.clip(solution, lo, hi)
        final = safe(solution)
        rss = float(final @ final)
        errors = self._standard_errors(safe, solution)
        parameters = [
            Parameter(name, float(value), float(error))
            for name, value, error in zip(names, solution, errors)
        ]
        rmse = math.sqrt(rss / n_obs)
        logger.info(
            "%s fit (%s): success=%s rmse=%.4g", model_name, self.algorithm, success, rmse
        )
        return EstimationResult(
            model_name=model_name,
            parameters=parameters,
            rss=rss,
            rmse=rmse,
            success=success,
            algorithm=self.algorithm,
            n_observations=n_obs,
            predicted=predict(solution),
        )


def write_estimation_report(
    results: Mapping[str, EstimationResult],
    path,
    algorithm: str,
    tolerance: float,
) -> Path:
    """Write fitted values, standard errors and fit statistics to a text file."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Parameter estimation results",
        "=" * 40,
        f"Algorithm: {algorithm}",
        f"Convergence tolerance: {tolerance:g}",
        "Residuals are scaled by the maximum observed value of each series.",
        "",
    ]
    for name, result in results.items():
        lines.append(f"Model: {name}")
        lines.append(f"  converged: {result.success}")
        lines.append(f"  observations: {result.n_observations}")
        lines.append(f"  RSS (scaled): {result.rss:.6g}")
        lines.append(f"  RMSE (scaled): {result.rmse:.6g}")
        for parameter in result.parameters:
            lines.append(
                f"  {parameter.name} = {parameter.value:.6g} "
                f"+/- {parameter.standard_error:.4g} (standard error)"
            )
        lines.append("")
    file_path.write_text("\n".join(lines), encoding="utf-8")
    return file_path
