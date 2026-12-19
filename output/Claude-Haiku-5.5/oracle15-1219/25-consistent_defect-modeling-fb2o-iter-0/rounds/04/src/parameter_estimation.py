"""Parameter estimation for SIR and SEIR models fitted to observed compartments."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Sequence, Tuple

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares, minimize

from config import write_lines

ALGORITHMS = ("least_squares", "nelder-mead")

SIR_GUESSES = [(0.2, 0.05), (0.5, 0.1), (1.0, 0.2), (0.1, 0.02)]
SEIR_GUESSES = [(0.3, 0.2, 0.1), (0.6, 0.3, 0.2), (1.0, 0.2, 0.05), (0.2, 0.1, 0.02)]


@dataclass
class EstimationResult:
    """Outcome of one fitting run."""

    model_name: str
    algorithm: str
    fitted_parameters: Dict[str, float]
    parameter_errors: Dict[str, float]
    error: float                      # RMSE of I and R (absolute counts)
    relative_error: float             # RMSE divided by the data scale
    converged: bool
    predicted_I: np.ndarray = field(default=None, repr=False)
    predicted_R: np.ndarray = field(default=None, repr=False)


def sir_rhs(y, t, beta: float, gamma: float, n: float):
    """Right-hand side of the SIR equations for odeint."""
    S, I, R = y
    infection = beta * S * I / n
    return [-infection, infection - gamma * I, gamma * I]


def seir_rhs(y, t, beta: float, sigma: float, gamma: float, n: float):
    """Right-hand side of the SEIR equations for odeint."""
    S, E, I, R = y
    infection = beta * S * I / n
    return [-infection, infection - sigma * E, sigma * E - gamma * I, gamma * I]


def predict_sir(params: Sequence[float], initial: Sequence[float],
                n_points: int, n: float) -> Tuple[np.ndarray, np.ndarray]:
    """Predicted (I, R) for SIR parameters (beta, gamma)."""
    beta, gamma = params
    sol = odeint(sir_rhs, np.asarray(initial, float),
                 np.arange(n_points, dtype=float), args=(beta, gamma, n))
    return sol[:, 1], sol[:, 2]


def predict_seir(params: Sequence[float], initial: Sequence[float],
                 n_points: int, n: float) -> Tuple[np.ndarray, np.ndarray]:
    """Predicted (I, R) for SEIR parameters (beta, sigma, gamma)."""
    beta, sigma, gamma = params
    sol = odeint(seir_rhs, np.asarray(initial, float),
                 np.arange(n_points, dtype=float), args=(beta, sigma, gamma, n))
    return sol[:, 2], sol[:, 3]


class ParameterEstimator:
    """Fits SIR or SEIR parameters to observed daily compartments.

    algorithm: "least_squares" (trust-region reflective, multi-start) or
    "nelder-mead" (simplex, multi-start). Both use bound constraints.
    """

    def __init__(self, algorithm: str = "least_squares",
                 convergence_tolerance: float = 1e-8) -> None:
        if algorithm not in ALGORITHMS:
            raise ValueError(f"unsupported algorithm '{algorithm}'; choose from {ALGORITHMS}")
        if not convergence_tolerance > 0:
            raise ValueError("convergence_tolerance must be positive")
        self.algorithm = algorithm
        self.convergence_tolerance = float(convergence_tolerance)

    def fit_sir(self, S, I, R, N: float) -> EstimationResult:
        """Estimate beta and gamma from observed S(0), I(t) and R(t)."""
        obs_I = np.asarray(I, float)
        obs_R = np.asarray(R, float)
        initial = [float(S[0]), float(I[0]), float(R[0])]
        n_points = len(obs_I)

        def predictor(p):
            return predict_sir(p, initial, n_points, N)

        return self._fit("SIR", ["beta", "gamma"], [1e-6, 1e-6], [5.0, 5.0],
                         SIR_GUESSES, predictor, obs_I, obs_R)

    def fit_seir(self, S, E, I, R, N: float) -> EstimationResult:
        """Estimate beta, sigma and gamma from observed compartments (I and R are fitted)."""
        obs_I = np.asarray(I, float)
        obs_R = np.asarray(R, float)
        initial = [float(S[0]), float(E[0]), float(I[0]), float(R[0])]
        n_points = len(obs_I)

        def predictor(p):
            return predict_seir(p, initial, n_points, N)

        return self._fit("SEIR", ["beta", "sigma", "gamma"], [1e-6, 1e-6, 1e-6],
                         [5.0, 5.0, 5.0], SEIR_GUESSES, predictor, obs_I, obs_R)

    def _fit(self, model_name: str, names: List[str], lower_b, upper_b,
             guesses, predictor: Callable, obs_I: np.ndarray,
             obs_R: np.ndarray) -> EstimationResult:
        lower = np.asarray(lower_b, float) * np.ones(len(names))
        upper = np.asarray(upper_b, float) * np.ones(len(names))
        tol = self.convergence_tolerance
        scale = max(1.0, float(np.max(np.abs(np.concatenate([obs_I, obs_R])))))

        def residuals(p):
            pred_I, pred_R = predictor(p)
            res = np.concatenate([pred_I - obs_I, pred_R - obs_R]) / scale
            return np.nan_to_num(res, nan=1e3, posinf=1e3, neginf=-1e3)

        best = None
        for guess in guesses:
            x0 = np.clip(np.asarray(guess, float), lower, upper)
            try:
                if self.algorithm == "least_squares":
                    sol = least_squares(residuals, x0, bounds=(lower, upper),
                                        xtol=tol, ftol=tol, gtol=tol, max_nfev=500)
                    x, cost = sol.x, float(sol.cost)
                    converged, jac = bool(sol.success), sol.jac
                else:
                    def objective(p):
                        r = residuals(np.clip(p, lower, upper))
                        return float(np.sum(r * r))

                    sol = minimize(objective, x0, method="Nelder-Mead",
                                   options={"xatol": tol, "fatol": tol, "maxiter": 2000})
                    x = np.clip(sol.x, lower, upper)
                    cost = float(objective(x))
                    converged, jac = bool(sol.success), None
            except (ValueError, RuntimeError, FloatingPointError):
                continue
            if best is None or cost < best[1]:
                best = (x, cost, converged, jac)
        if best is None:
            raise RuntimeError(f"{model_name} fitting failed for all initial guesses")

        x, _cost, converged, jac = best
        pred_I, pred_R = predictor(x)
        residual = np.concatenate([pred_I - obs_I, pred_R - obs_R])
        rmse = float(np.sqrt(np.mean(residual ** 2)))
        std_errors = self._standard_errors(jac, residuals(x), len(names))
        return EstimationResult(
            model_name=model_name,
            algorithm=self.algorithm,
            fitted_parameters={n: float(v) for n, v in zip(names, x)},
            parameter_errors={n: float(e) for n, e in zip(names, std_errors)},
            error=rmse,
            relative_error=rmse / scale,
            converged=converged,
            predicted_I=np.asarray(pred_I, float),
            predicted_R=np.asarray(pred_R, float),
        )

    @staticmethod
    def _standard_errors(jac, residual: np.ndarray, n_params: int) -> List[float]:
        """Approximate standard errors from the Jacobian (NaN when unavailable)."""
        nan_list = [float("nan")] * n_params
        if jac is None or not np.all(np.isfinite(jac)):
            return nan_list
        dof = max(1, residual.size - n_params)
        s2 = float(np.sum(residual ** 2)) / dof
        try:
            cov = np.linalg.pinv(jac.T @ jac) * s2
        except np.linalg.LinAlgError:
            return nan_list
        return [float(v) for v in np.sqrt(np.clip(np.diag(cov), 0.0, None))]


def write_estimation_report(results: List[EstimationResult], path,
                            notes: Sequence[str] = ()) -> Path:
    """Write fitted parameters, errors and fit quality for all estimation runs."""
    lines = ["Parameter estimation results", "=" * 40]
    for res in results:
        lines.append(f"Model: {res.model_name} | algorithm: {res.algorithm} | "
                     f"converged: {res.converged}")
        for name, value in res.fitted_parameters.items():
            err = res.parameter_errors.get(name, float("nan"))
            lines.append(f"  {name} = {value:.6f} (standard error {err:.6g})")
        lines.append(f"  RMSE (I and R, counts) = {res.error:.2f}")
        lines.append(f"  relative RMSE = {res.relative_error:.4%}")
        lines.append("")
    lines.extend(notes)
    return write_lines(Path(path), lines)
