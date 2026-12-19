"""Parameter estimation for the SI, SIR and SEIR models using observed data."""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from typing import Callable, Dict, List

import numpy as np
from scipy.optimize import least_squares, minimize

from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from utils import ensure_dir, get_logger

logger = get_logger()


@dataclass
class ParameterEstimate:
    """A fitted parameter with its estimated standard error."""

    parameter_name: str
    fitted_value: float
    estimation_error: float


@dataclass
class EstimationResult:
    """Outcome of fitting one model to observed data."""

    model_name: str
    algorithm: str
    estimates: List[ParameterEstimate]
    predicted: Dict[str, np.ndarray]
    targets: List[str]
    rmse: float
    sse: float


def _standard_errors(residual_fn, x: np.ndarray, upper: np.ndarray, rel_step=1e-6):
    """Approximate parameter standard errors from the numerical Jacobian."""
    base = residual_fn(x)
    jac = np.empty((base.size, x.size))
    for j in range(x.size):
        step = rel_step * max(1.0, abs(x[j]))
        if x[j] + step > upper[j]:
            step = -step
        shifted = x.copy()
        shifted[j] += step
        jac[:, j] = (residual_fn(shifted) - base) / step
    dof = max(base.size - x.size, 1)
    s2 = float(base @ base) / dof
    try:
        cov = s2 * np.linalg.pinv(jac.T @ jac)
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:  # pragma: no cover - numerical edge case
        return np.full(x.size, np.nan)


class ParameterEstimator:
    """Fit SI, SIR and SEIR models to observed daily compartments.

    Each fit minimises scaled residuals on the observed infectious (I) and,
    where applicable, recovered (R) series. Two algorithms are run:
    bounded least squares (TRF) and Nelder-Mead; the solution with the lower
    sum of squares is kept. The estimation error is the standard error from
    the Jacobian at the solution.

    For the SEIR fit the transmission parameter is the effective rate beta*r,
    with the contact rate r fixed to 1.
    """

    algorithm_name = "least_squares (TRF) + Nelder-Mead, best sum of squares kept"

    def __init__(self, observed: Dict[str, np.ndarray], population: float):
        if population <= 0:
            raise ValueError(f"population must be positive, got {population}")
        for key in ("E", "I", "R"):
            if key not in observed:
                raise ValueError(f"observed data missing series '{key}'")
        self.observed = {
            key: np.asarray(observed[key], dtype=float) for key in ("E", "I", "R")
        }
        lengths = {len(v) for v in self.observed.values()}
        if len(lengths) != 1:
            raise ValueError("observed series must have equal lengths")
        n_points = lengths.pop()
        if n_points < 3:
            raise ValueError("at least three observations are required for estimation")
        self.population = int(round(float(population)))
        self.days = n_points - 1

    def _initial_state(self):
        """Initial E, I, R counts taken from the first observation."""
        e0 = max(0, int(round(self.observed["E"][0])))
        i0 = max(1, int(round(self.observed["I"][0])))
        r0 = max(0, int(round(self.observed["R"][0])))
        return e0, i0, r0

    def _fit(self, model_name, names, x0, lower, upper, simulate, targets):
        obs = self.observed
        scales = {k: max(float(np.max(np.abs(obs[k]))), 1.0) for k in targets}
        n_res = len(targets) * (self.days + 1)
        penalty = 1e3

        def residuals(x):
            try:
                pred = simulate(x)
            except ValueError:
                return np.full(n_res, penalty)
            return np.concatenate(
                [(np.asarray(pred[k], dtype=float) - obs[k]) / scales[k] for k in targets]
            )

        def cost(x):
            r = residuals(x)
            return float(r @ r)

        x0 = np.asarray(x0, dtype=float)
        lower = np.asarray(lower, dtype=float)
        upper = np.asarray(upper, dtype=float)
        ls_result = least_squares(
            residuals, x0, bounds=(lower, upper), method="trf", max_nfev=1000
        )
        nm_result = minimize(
            cost,
            x0,
            method="Nelder-Mead",
            bounds=list(zip(lower, upper)),
            options={"maxiter": 4000, "xatol": 1e-9, "fatol": 1e-12},
        )
        candidates = {
            "least_squares": np.clip(ls_result.x, lower, upper),
            "nelder_mead": np.clip(nm_result.x, lower, upper),
        }
        costs = {name: cost(x) for name, x in candidates.items()}
        best_name = min(costs, key=costs.get)
        best_x = candidates[best_name]

        errors = _standard_errors(residuals, best_x, upper)
        predicted = {k: np.asarray(v, dtype=float) for k, v in simulate(best_x).items()}
        sse = float(sum(np.sum((predicted[k] - obs[k]) ** 2) for k in targets))
        rmse = math.sqrt(sse / (len(targets) * (self.days + 1)))
        estimates = [
            ParameterEstimate(name, float(value), float(err))
            for name, value, err in zip(names, best_x, errors)
        ]
        logger.info(
            "%s fit: %s, RMSE=%.4f",
            model_name,
            ", ".join(f"{e.parameter_name}={e.fitted_value:.6g}" for e in estimates),
            rmse,
        )
        return EstimationResult(
            model_name=model_name,
            algorithm=best_name,
            estimates=estimates,
            predicted=predicted,
            targets=list(targets),
            rmse=rmse,
            sse=sse,
        )

    def estimate_si(self) -> EstimationResult:
        """Fit the SI model (beta*r) to the infectious series."""
        _, i0, _ = self._initial_state()
        s0 = self.population - i0

        def simulate(x):
            return SIModel(
                {
                    "N": self.population,
                    "beta": float(x[0]),
                    "r": 1.0,
                    "S0": s0,
                    "I0": i0,
                    "days": self.days,
                    "dt": 1.0,
                }
            ).run_simulation()

        return self._fit(
            "SI", ["beta"], [0.1], [1e-6], [5.0], simulate, ["I"]
        )

    def estimate_sir(self) -> EstimationResult:
        """Fit the SIR model (beta, gamma) to the infectious and recovered series."""
        _, i0, r0 = self._initial_state()
        s0 = self.population - i0 - r0

        def simulate(x):
            return SIRModel(
                {
                    "N": self.population,
                    "beta": float(x[0]),
                    "gamma": float(x[1]),
                    "S0": s0,
                    "I0": i0,
                    "R0": r0,
                    "days": self.days,
                    "dt": 1.0,
                }
            ).run_simulation()

        return self._fit(
            "SIR",
            ["beta", "gamma"],
            [0.2, 0.1],
            [1e-6, 1e-6],
            [5.0, 1.0],
            simulate,
            ["I", "R"],
        )

    def estimate_seir(self) -> EstimationResult:
        """Fit the SEIR model (beta*r, sigma, gamma) to the infectious and recovered series."""
        e0, i0, r0 = self._initial_state()
        s0 = self.population - e0 - i0 - r0

        def simulate(x):
            return SEIRModel(
                {
                    "N": self.population,
                    "beta": float(x[0]),
                    "sigma": float(x[1]),
                    "gamma": float(x[2]),
                    "r": 1.0,
                    "S0": s0,
                    "E0": e0,
                    "I0": i0,
                    "R0": r0,
                    "days": self.days,
                    "dt": 1.0,
                }
            ).run_simulation()

        return self._fit(
            "SEIR",
            ["beta", "sigma", "gamma"],
            [0.3, 0.2, 0.1],
            [1e-6, 1e-3, 1e-3],
            [5.0, 2.0, 1.0],
            simulate,
            ["I", "R"],
        )

    def estimate_all(self) -> List[EstimationResult]:
        """Fit SI, SIR and SEIR models and return the results in that order."""
        return [self.estimate_si(), self.estimate_sir(), self.estimate_seir()]


def _derived_r0(result: EstimationResult):
    values = {e.parameter_name: e.fitted_value for e in result.estimates}
    if "beta" in values and "gamma" in values and values["gamma"] > 0:
        return values["beta"] / values["gamma"]
    return None


def write_estimation_report(
    results: List[EstimationResult], path: str, population: float, days: int
) -> str:
    """Write fitted parameters, standard errors and fit statistics to a text file."""
    parent = os.path.dirname(path)
    if parent:
        ensure_dir(parent)
    lines = [
        "Parameter estimation results",
        "=" * 64,
        f"Population N: {population:g}",
        f"Observation days: {days} (day 0 .. day {days})",
        f"Algorithm: {ParameterEstimator.algorithm_name}",
        "",
    ]
    for res in results:
        lines.append(f"Model: {res.model_name}")
        lines.append(f"  Fitted targets: {', '.join(res.targets)}")
        lines.append(f"  Selected algorithm: {res.algorithm}")
        for est in res.estimates:
            lines.append(
                f"  {est.parameter_name:<8s} = {est.fitted_value:.6g}"
                f"   (standard error {est.estimation_error:.4g})"
            )
        r0 = _derived_r0(res)
        if r0 is not None:
            lines.append(f"  Basic reproduction number beta/gamma = {r0:.4f}")
        lines.append(f"  RMSE = {res.rmse:.4f}   SSE = {res.sse:.4f}")
        lines.append("")
    lines.append(
        "Note: for SEIR and SI the parameter 'beta' is the effective rate beta*r "
        "with the contact rate r fixed to 1."
    )
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("parameter estimation report written to %s", path)
    return path
