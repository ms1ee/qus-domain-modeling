"""Parameter estimation for the SIR and SEIR models.

Two optimisers are available: bounded least squares (``least_squares``, the
default, which also yields standard errors) and bounded Nelder-Mead
(``nelder_mead``).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple, Union

import numpy as np
from scipy import optimize

from models.base import to_float, to_int
from models.seir_model import SEIRModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

SUPPORTED_ALGORITHMS = ("least_squares", "nelder_mead")
SIMULATION_DT = 0.1


@dataclass
class EstimationResult:
    """Outcome of a parameter fit."""

    model_name: str
    fitted_beta: float
    fitted_gamma: float
    fitted_sigma: Optional[float]
    error: float
    algorithm: str
    success: bool
    standard_errors: Dict[str, float] = field(default_factory=dict)
    predicted: Dict[str, np.ndarray] = field(default_factory=dict, repr=False)

    @property
    def basic_reproduction_number(self) -> float:
        """R0 = beta / gamma."""
        return self.fitted_beta / self.fitted_gamma


def _prepare_series(series: Sequence[Sequence[float]]) -> List[np.ndarray]:
    """Convert observation sequences to validated float arrays."""
    arrays: List[np.ndarray] = []
    for values in series:
        arr = np.asarray(values, dtype=float).ravel()
        if arr.size < 3:
            raise ValueError("at least three observations are required for fitting")
        if not np.all(np.isfinite(arr)):
            raise ValueError("observations contain non-finite values")
        arrays.append(arr)
    if any(arr.size != arrays[0].size for arr in arrays):
        raise ValueError("observation series must have equal length")
    return arrays


def _rmse(predicted: Sequence[np.ndarray], observed: Sequence[np.ndarray]) -> float:
    """Root-mean-square error over all supplied series."""
    diffs = np.concatenate([(p - o) ** 2 for p, o in zip(predicted, observed)])
    return float(np.sqrt(np.mean(diffs)))


def _standard_errors(
    jac: Optional[np.ndarray], residuals: np.ndarray, names: Sequence[str]
) -> Dict[str, float]:
    """Asymptotic standard errors from the Jacobian of a least-squares fit."""
    nan_result = {name: float("nan") for name in names}
    if jac is None:
        return nan_result
    dof = max(residuals.size - len(names), 1)
    s2 = float(np.sum(residuals ** 2)) / dof
    try:
        cov = np.linalg.pinv(jac.T @ jac) * s2
    except np.linalg.LinAlgError:
        return nan_result
    se = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    return {name: float(value) for name, value in zip(names, se)}


class ParameterEstimator:
    """Fit SIR and SEIR parameters to observed daily compartment counts."""

    def __init__(
        self,
        algorithm: str = "least_squares",
        convergence_tolerance: float = 1e-8,
        max_iterations: int = 200,
    ) -> None:
        if algorithm not in SUPPORTED_ALGORITHMS:
            raise ValueError(f"unsupported algorithm '{algorithm}'; choose from {SUPPORTED_ALGORITHMS}")
        self.algorithm = algorithm
        self.tolerance = to_float(convergence_tolerance, "convergence tolerance", minimum=0.0, inclusive=False)
        self.max_iterations = to_int(max_iterations, "max iterations", minimum=1)

    # ------------------------------------------------------------------
    def _optimise(
        self,
        residuals: Callable[[np.ndarray], np.ndarray],
        x0: Sequence[float],
        lower: Sequence[float],
        upper: Sequence[float],
    ) -> Tuple[np.ndarray, bool, Optional[np.ndarray], np.ndarray]:
        """Run the chosen optimiser; returns (x, success, jacobian, residuals)."""
        x0 = np.asarray(x0, dtype=float)
        lower = np.asarray(lower, dtype=float)
        upper = np.asarray(upper, dtype=float)
        if self.algorithm == "least_squares":
            result = optimize.least_squares(
                residuals,
                x0,
                bounds=(lower, upper),
                xtol=self.tolerance,
                ftol=self.tolerance,
                gtol=self.tolerance,
                max_nfev=self.max_iterations * 20,
            )
            return result.x, bool(result.success), result.jac, result.fun

        def cost(params: np.ndarray) -> float:
            res = residuals(params)
            return float(np.dot(res, res))

        result = optimize.minimize(
            cost,
            x0,
            method="Nelder-Mead",
            bounds=list(zip(lower, upper)),
            options={
                "maxiter": self.max_iterations * 10,
                "xatol": self.tolerance,
                "fatol": self.tolerance,
            },
        )
        return result.x, bool(result.success), None, residuals(result.x)

    # ------------------------------------------------------------------
    def fit_sir(self, observed_I: Sequence[float], observed_R: Sequence[float], population: float) -> EstimationResult:
        """Estimate beta and gamma of the SIR model from I(t) and R(t)."""
        obs_i, obs_r = _prepare_series([observed_I, observed_R])
        n = to_int(population, "population", minimum=1)
        days = obs_i.size - 1
        i0 = max(float(obs_i[0]), 1.0)
        r0 = max(float(obs_r[0]), 0.0)
        if i0 + r0 >= n:
            raise ValueError("population is too small for the observed initial state")
        scale_i = max(float(np.max(obs_i)), 1.0)
        scale_r = max(float(np.max(obs_r)), 1.0)

        def simulate(params: np.ndarray) -> Dict[str, np.ndarray]:
            beta, gamma = float(params[0]), float(params[1])
            model = SIRModel(
                {
                    "N": n,
                    "beta": beta,
                    "gamma": gamma,
                    "S0": n - i0 - r0,
                    "I0": i0,
                    "R0": r0,
                    "days": days,
                    "dt": SIMULATION_DT,
                }
            )
            out = model.run_simulation()
            return {"I": out["I"], "R": out["R"]}

        def residuals(params: np.ndarray) -> np.ndarray:
            sim = simulate(params)
            return np.concatenate([(sim["I"] - obs_i) / scale_i, (sim["R"] - obs_r) / scale_r])

        x, success, jac, res_vec = self._optimise(residuals, [0.3, 0.1], [1e-6, 1e-6], [5.0, 5.0])
        sim = simulate(x)
        names = ("beta", "gamma")
        result = EstimationResult(
            model_name="SIR",
            fitted_beta=float(x[0]),
            fitted_gamma=float(x[1]),
            fitted_sigma=None,
            error=_rmse([sim["I"], sim["R"]], [obs_i, obs_r]),
            algorithm=self.algorithm,
            success=success,
            standard_errors=_standard_errors(jac, res_vec, names),
            predicted={"I": sim["I"], "R": sim["R"]},
        )
        logger.info("SIR fit: beta=%.5f gamma=%.5f RMSE=%.2f", result.fitted_beta, result.fitted_gamma, result.error)
        return result

    def fit_seir(
        self,
        observed_E: Sequence[float],
        observed_I: Sequence[float],
        observed_R: Sequence[float],
        population: float,
    ) -> EstimationResult:
        """Estimate beta, sigma and gamma of the SEIR model from I(t) and R(t)."""
        obs_e, obs_i, obs_r = _prepare_series([observed_E, observed_I, observed_R])
        n = to_int(population, "population", minimum=1)
        days = obs_i.size - 1
        e0 = max(float(obs_e[0]), 0.0)
        i0 = max(float(obs_i[0]), 1.0)
        r0 = max(float(obs_r[0]), 0.0)
        if e0 + i0 + r0 >= n:
            raise ValueError("population is too small for the observed initial state")
        scale_i = max(float(np.max(obs_i)), 1.0)
        scale_r = max(float(np.max(obs_r)), 1.0)

        def simulate(params: np.ndarray) -> Dict[str, np.ndarray]:
            model = SEIRModel(
                {
                    "N": n,
                    "beta": float(params[0]),
                    "sigma": float(params[1]),
                    "gamma": float(params[2]),
                    "S0": n - e0 - i0 - r0,
                    "E0": e0,
                    "I0": i0,
                    "R0": r0,
                    "days": days,
                    "dt": SIMULATION_DT,
                }
            )
            out = model.run_simulation()
            return {"S": out["S"], "E": out["E"], "I": out["I"], "R": out["R"]}

        def residuals(params: np.ndarray) -> np.ndarray:
            sim = simulate(params)
            return np.concatenate([(sim["I"] - obs_i) / scale_i, (sim["R"] - obs_r) / scale_r])

        x, success, jac, res_vec = self._optimise(
            residuals, [0.3, 0.2, 0.1], [1e-6, 1e-6, 1e-6], [5.0, 5.0, 5.0]
        )
        sim = simulate(x)
        result = EstimationResult(
            model_name="SEIR",
            fitted_beta=float(x[0]),
            fitted_gamma=float(x[2]),
            fitted_sigma=float(x[1]),
            error=_rmse([sim["I"], sim["R"]], [obs_i, obs_r]),
            algorithm=self.algorithm,
            success=success,
            standard_errors=_standard_errors(jac, res_vec, ("beta", "sigma", "gamma")),
            predicted=sim,
        )
        logger.info(
            "SEIR fit: beta=%.5f sigma=%.5f gamma=%.5f RMSE=%.2f",
            result.fitted_beta,
            result.fitted_sigma,
            result.fitted_gamma,
            result.error,
        )
        return result


def write_estimation_results(
    results: Sequence[EstimationResult],
    path: Union[str, Path],
    population: float,
    algorithm: str,
    n_points: int,
) -> Path:
    """Write fitted values and errors to a text file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Parameter estimation results",
        "=" * 60,
        f"Population N: {population:.0f}",
        f"Observation points: {n_points}",
        f"Algorithm: {algorithm}",
        "Error = root-mean-square error of I(t) and R(t) (absolute counts)",
        "",
    ]
    for res in results:
        lines.append(f"{res.model_name} model")
        lines.append(f"  beta  = {res.fitted_beta:.6f}  (std. error {res.standard_errors.get('beta', float('nan')):.6g})")
        if res.fitted_sigma is not None:
            lines.append(f"  sigma = {res.fitted_sigma:.6f}  (std. error {res.standard_errors.get('sigma', float('nan')):.6g})")
        lines.append(f"  gamma = {res.fitted_gamma:.6f}  (std. error {res.standard_errors.get('gamma', float('nan')):.6g})")
        lines.append(f"  R0 = beta/gamma = {res.basic_reproduction_number:.4f}")
        lines.append(f"  error (RMSE) = {res.error:.4f}")
        lines.append(f"  converged = {'yes' if res.success else 'no'}")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
