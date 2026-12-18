"""Parameter estimation for SI, SIR and SEIR models fitted to processed Hubei data.

All models are fitted on population fractions (N = 1) to keep the ODE solver
well scaled. Three optimisation algorithms are used per model: bounded
least squares (trf), Nelder-Mead and differential evolution. Standard errors
come from a finite-difference Jacobian of the residuals at the optimum.
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple, Union

import numpy as np
import pandas as pd
from scipy.integrate import solve_ivp
from scipy.optimize import differential_evolution, least_squares, minimize

logger = logging.getLogger(__name__)

FIT_METHODS = ("least_squares", "nelder_mead", "differential_evolution")


@dataclass
class ParameterEstimate:
    """A fitted parameter with its standard error and the method used."""

    parameterName: str
    fittedValue: float
    estimationError: float
    method: str


@dataclass
class FitResult:
    """Result of fitting one model with one optimisation method."""

    modelName: str
    method: str
    parameters: Dict[str, float]
    standardErrors: Dict[str, float]
    sse: float
    rmse: float
    success: bool = True


@dataclass
class ModelSpec:
    """Description of a fitted compartment model (population-fraction form)."""

    name: str
    param_names: Tuple[str, ...]
    bounds: Tuple[Tuple[float, float], ...]
    initial_guess: Tuple[float, ...]
    rhs: Callable[[np.ndarray, np.ndarray], np.ndarray]
    output_index: Dict[str, int]
    state_names: Tuple[str, ...]


def _si_rhs(y: np.ndarray, p: np.ndarray) -> np.ndarray:
    s, i = y
    infection = p[0] * s * i
    return np.array([-infection, infection])


def _sir_rhs(y: np.ndarray, p: np.ndarray) -> np.ndarray:
    s, i, r = y
    beta, gamma = p
    infection = beta * s * i
    return np.array([-infection, infection - gamma * i, gamma * i])


def _seir_rhs(y: np.ndarray, p: np.ndarray) -> np.ndarray:
    s, e, i, r = y
    beta, sigma, gamma = p
    infection = beta * s * i
    return np.array([-infection, infection - sigma * e, sigma * e - gamma * i, gamma * i])


def build_model_specs() -> Dict[str, ModelSpec]:
    """Model specifications for SI, SIR and SEIR fitting."""
    return {
        "SI": ModelSpec("SI", ("beta_eff",), ((0.0, 5.0),), (0.3,), _si_rhs,
                        {"I": 1}, ("S", "I")),
        "SIR": ModelSpec("SIR", ("beta", "gamma"), ((0.0, 5.0), (1e-4, 2.0)), (0.3, 0.1), _sir_rhs,
                         {"I": 1, "R": 2}, ("S", "I", "R")),
        "SEIR": ModelSpec("SEIR", ("beta_eff", "sigma", "gamma"),
                          ((0.0, 5.0), (1e-3, 2.0), (1e-4, 2.0)), (0.3, 0.2, 0.1), _seir_rhs,
                          {"I": 2, "R": 3}, ("S", "E", "I", "R")),
    }


class ParameterEstimator:
    """Fits SI, SIR and SEIR models to S/E/I/R data derived from cumulative counts."""

    def __init__(self, data: pd.DataFrame, population: float, random_seed: int = 0) -> None:
        missing = [c for c in ("S", "E", "I", "R") if c not in data.columns]
        if missing:
            raise ValueError(f"estimation data lacks columns: {missing}")
        if len(data) < 3:
            raise ValueError("at least three observations are required for estimation")
        self.population = float(population)
        if self.population <= 0:
            raise ValueError("population must be positive")
        self.seed = int(random_seed)
        self.t = np.arange(len(data), dtype=float)
        self.frac = {c: data[c].to_numpy(float) / self.population for c in ("S", "E", "I", "R")}
        self.observed = {"I": self.frac["I"], "R": self.frac["R"]}
        self.counts = {"I": data["I"].to_numpy(float), "R": data["R"].to_numpy(float)}
        self.specs = build_model_specs()
        self.fits: Dict[str, List[FitResult]] = {}
        self.best: Dict[str, FitResult] = {}

    # ----------------------------------------------------------- model pieces
    def _initial_state(self, name: str) -> np.ndarray:
        i0 = max(self.frac["I"][0], 1.0 / self.population)
        r0 = self.frac["R"][0]
        e0 = self.frac["E"][0]
        if name == "SI":
            state = [1.0 - i0, i0]
        elif name == "SIR":
            state = [1.0 - i0 - r0, i0, r0]
        else:
            state = [1.0 - e0 - i0 - r0, e0, i0, r0]
        return np.maximum(np.array(state, dtype=float), 0.0)

    def _simulate(self, spec: ModelSpec, params: np.ndarray, y0: np.ndarray) -> Optional[np.ndarray]:
        try:
            sol = solve_ivp(
                lambda _t, y: spec.rhs(y, params),
                (self.t[0], self.t[-1]),
                y0,
                t_eval=self.t,
                method="LSODA",
                rtol=1e-6,
                atol=1e-10,
            )
        except (ValueError, FloatingPointError, ArithmeticError):
            return None
        if not sol.success or sol.y.shape[1] != len(self.t) or not np.all(np.isfinite(sol.y)):
            return None
        return sol.y

    def _residual_function(self, spec: ModelSpec) -> Callable[[np.ndarray], np.ndarray]:
        y0 = self._initial_state(spec.name)
        scales = {k: max(float(np.max(np.abs(self.observed[k]))), 1e-12) for k in spec.output_index}
        size = len(self.t) * len(spec.output_index)

        def residual(params: np.ndarray) -> np.ndarray:
            y = self._simulate(spec, params, y0)
            if y is None:
                return np.full(size, 1e3)
            parts = [(y[idx] - self.observed[name]) / scales[name] for name, idx in spec.output_index.items()]
            return np.concatenate(parts)

        return residual

    def predict(self, name: str, params: Union[Sequence[float], Dict[str, float]]) -> Dict[str, np.ndarray]:
        """Predicted absolute counts for every compartment of model ``name``."""
        spec = self.specs[name]
        if isinstance(params, dict):
            vector = np.array([params[p] for p in spec.param_names], dtype=float)
        else:
            vector = np.asarray(params, dtype=float)
        y = self._simulate(spec, vector, self._initial_state(name))
        if y is None:
            raise RuntimeError(f"model {name} could not be integrated with the given parameters")
        prediction = {state: y[idx] * self.population for idx, state in enumerate(spec.state_names)}
        prediction["time"] = self.t.copy()
        return prediction

    # ------------------------------------------------------------- algorithms
    def _run_method(self, spec: ModelSpec, method: str, residual) -> np.ndarray:
        lows = np.array([b[0] for b in spec.bounds])
        highs = np.array([b[1] for b in spec.bounds])
        x0 = np.array(spec.initial_guess, dtype=float)
        if method == "least_squares":
            result = least_squares(residual, x0, bounds=(lows, highs), method="trf", max_nfev=300)
            return result.x
        if method == "nelder_mead":
            result = minimize(
                lambda p: float(np.sum(residual(p) ** 2)),
                x0,
                method="Nelder-Mead",
                bounds=list(spec.bounds),
                options={"maxiter": 400, "xatol": 1e-7, "fatol": 1e-12},
            )
            return np.clip(result.x, lows, highs)
        if method == "differential_evolution":
            result = differential_evolution(
                lambda p: float(np.sum(residual(p) ** 2)),
                bounds=list(spec.bounds),
                seed=self.seed,
                maxiter=40,
                tol=1e-8,
                polish=True,
            )
            return result.x
        raise ValueError(f"unknown estimation method: {method}")

    @staticmethod
    def _standard_errors(residual, params: np.ndarray) -> np.ndarray:
        """Standard errors from the finite-difference Jacobian of the residuals."""
        base = residual(params)
        n_obs, k = base.size, params.size
        jac = np.zeros((n_obs, k))
        for j in range(k):
            step = 1e-6 * max(1.0, abs(params[j]))
            shifted = params.copy()
            shifted[j] += step
            jac[:, j] = (residual(shifted) - base) / step
        dof = max(n_obs - k, 1)
        sigma2 = float(base @ base) / dof
        try:
            cov = np.linalg.pinv(jac.T @ jac) * sigma2
            return np.sqrt(np.clip(np.diag(cov), 0.0, None))
        except np.linalg.LinAlgError:
            return np.full(k, math.nan)

    def _count_rmse(self, spec: ModelSpec, params: np.ndarray) -> float:
        prediction = self.predict(spec.name, params)
        diffs = [prediction[name] - self.counts[name] for name in spec.output_index]
        stacked = np.concatenate(diffs)
        return float(np.sqrt(np.mean(stacked ** 2)))

    # --------------------------------------------------------------- fitting
    def fit_model(self, name: str, methods: Sequence[str] = FIT_METHODS) -> Optional[FitResult]:
        """Fit model ``name`` with every method; the best (lowest SSE) is kept in ``self.best``."""
        spec = self.specs[name]
        residual = self._residual_function(spec)
        lows = np.array([b[0] for b in spec.bounds])
        highs = np.array([b[1] for b in spec.bounds])
        best: Optional[FitResult] = None
        self.fits.setdefault(name, [])
        for method in methods:
            try:
                params = np.asarray(self._run_method(spec, method, residual), dtype=float)
            except Exception as exc:  # solver failures must not stop the pipeline
                logger.warning("%s fit with %s failed: %s", name, method, exc)
                continue
            if not np.all(np.isfinite(params)):
                logger.warning("%s fit with %s returned non-finite parameters", name, method)
                continue
            params = np.clip(params, lows, highs)
            residuals = residual(params)
            sse = float(residuals @ residuals)
            errors = self._standard_errors(residual, params)
            fit = FitResult(
                modelName=name,
                method=method,
                parameters=dict(zip(spec.param_names, [float(v) for v in params])),
                standardErrors=dict(zip(spec.param_names, [float(v) for v in errors])),
                sse=sse,
                rmse=self._count_rmse(spec, params),
            )
            self.fits[name].append(fit)
            if best is None or fit.sse < best.sse:
                best = fit
        if best is not None:
            self.best[name] = best
        return best

    def fit_all(self, methods: Sequence[str] = FIT_METHODS) -> Dict[str, FitResult]:
        """Fit SI, SIR and SEIR; returns the best fit per model."""
        for name in self.specs:
            self.fit_model(name, methods)
        return dict(self.best)

    def estimates(self) -> List[ParameterEstimate]:
        """Flat list of the best-fit parameter estimates for all models."""
        records = []
        for name, fit in self.best.items():
            for param, value in fit.parameters.items():
                records.append(ParameterEstimate(
                    parameterName=f"{name}.{param}",
                    fittedValue=value,
                    estimationError=fit.standardErrors[param],
                    method=fit.method,
                ))
        return records
