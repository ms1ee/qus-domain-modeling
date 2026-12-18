"""Parameter estimation for SI, SIR and SEIR models fitted to observed data."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import differential_evolution, least_squares, minimize

from models.common import check_number

logger = logging.getLogger(__name__)

SUPPORTED_METHODS = ("least_squares", "nelder-mead", "differential_evolution")
PENALTY = 1e3


@dataclass
class EstimationResult:
    """A single fitted parameter with its standard error."""
    parameter_name: str
    fitted_value: float
    error: float


@dataclass
class FitReport:
    """Outcome of fitting one model to data."""
    model_name: str
    method: str
    results: list = field(default_factory=list)
    rmse: float = float("nan")
    nfev: int = 0
    success: bool = False
    predicted_I: np.ndarray = field(default_factory=lambda: np.empty(0))


def _si_rhs(t, y, p, N):
    """SI right-hand side; p = [beta]."""
    beta = p[0]
    S, I = y
    infection = beta * S * I / N
    return [-infection, infection]


def _sir_rhs(t, y, p, N):
    """SIR right-hand side; p = [beta, gamma]."""
    beta, gamma = p
    S, I, _ = y
    infection = beta * S * I / N
    return [-infection, infection - gamma * I, gamma * I]


def _seir_rhs(t, y, p, N):
    """SEIR right-hand side; p = [beta, sigma, gamma]."""
    beta, sigma, gamma = p
    S, E, I, _ = y
    infection = beta * S * I / N
    return [-infection, infection - sigma * E, sigma * E - gamma * I, gamma * I]


def _as_series(values, name: str) -> np.ndarray:
    """Validate a 1-D finite observation array."""
    arr = np.asarray(values, dtype=float)
    if arr.ndim != 1 or arr.size < 3:
        raise ValueError(f"{name} must be a 1-D array with at least 3 values")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contains non-finite values")
    return arr


def _standard_errors(residual_fn, params: np.ndarray) -> np.ndarray:
    """Approximate parameter standard errors from the numerical Jacobian."""
    r0 = residual_fn(params)
    n, k = r0.size, params.size
    jac = np.zeros((n, k))
    for j in range(k):
        h = 1e-6 * max(abs(params[j]), 1e-6)
        plus, minus = params.copy(), params.copy()
        plus[j] += h
        minus[j] -= h
        jac[:, j] = (residual_fn(plus) - residual_fn(minus)) / (2.0 * h)
    dof = max(n - k, 1)
    sigma2 = float(r0 @ r0) / dof
    try:
        cov = np.linalg.pinv(jac.T @ jac) * sigma2
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        return np.full(k, np.nan)


class ParameterEstimator:
    """Fits epidemic model parameters to observed series.

    Supported methods: "least_squares" (trust-region reflective),
    "nelder-mead" and "differential_evolution".
    """

    def __init__(self, method: str = "least_squares", max_iterations: int = 500,
                 tolerance: float = 1e-8):
        if method not in SUPPORTED_METHODS:
            raise ValueError(f"method must be one of {SUPPORTED_METHODS}, got {method!r}")
        self.method = method
        self.max_iterations = int(check_number("max_iterations", max_iterations, minimum=1))
        self.tolerance = check_number("tolerance", tolerance, minimum=0.0, strict=True)

    def fit_si(self, t, I_obs, N: float) -> FitReport:
        """Estimate beta of the SI model from infected counts."""
        I_obs = _as_series(I_obs, "I_obs")
        t = self._time(t, I_obs)
        N = check_number("N", N, minimum=0.0, strict=True)
        if I_obs[0] <= 0 or I_obs[0] >= N:
            raise ValueError("initial infected count must lie in (0, N)")
        y0 = [N - I_obs[0], I_obs[0]]
        return self._fit("SI", ["beta"], [0.2], [(1e-6, 5.0)], _si_rhs, y0, t,
                         [(1, I_obs)], 1, N)

    def fit_sir(self, t, I_obs, R_obs, N: float) -> FitReport:
        """Estimate beta and gamma of the SIR model from I and R series."""
        I_obs = _as_series(I_obs, "I_obs")
        R_obs = _as_series(R_obs, "R_obs")
        t = self._time(t, I_obs)
        N = check_number("N", N, minimum=0.0, strict=True)
        if I_obs[0] + R_obs[0] >= N:
            raise ValueError("initial I + R must be below N")
        y0 = [N - I_obs[0] - R_obs[0], I_obs[0], R_obs[0]]
        return self._fit("SIR", ["beta", "gamma"], [0.2, 0.1],
                         [(1e-6, 5.0), (1e-6, 5.0)], _sir_rhs, y0, t,
                         [(1, I_obs), (2, R_obs)], 1, N)

    def fit_seir(self, t, E_obs, I_obs, R_obs, N: float) -> FitReport:
        """Estimate beta, sigma and gamma of the SEIR model from I and R series."""
        E_obs = _as_series(E_obs, "E_obs")
        I_obs = _as_series(I_obs, "I_obs")
        R_obs = _as_series(R_obs, "R_obs")
        t = self._time(t, I_obs)
        N = check_number("N", N, minimum=0.0, strict=True)
        if E_obs[0] + I_obs[0] + R_obs[0] >= N:
            raise ValueError("initial E + I + R must be below N")
        y0 = [N - E_obs[0] - I_obs[0] - R_obs[0], E_obs[0], I_obs[0], R_obs[0]]
        return self._fit("SEIR", ["beta", "sigma", "gamma"], [0.2, 0.2, 0.1],
                         [(1e-6, 5.0), (1e-6, 5.0), (1e-6, 5.0)], _seir_rhs, y0, t,
                         [(2, I_obs), (3, R_obs)], 2, N)

    @staticmethod
    def _time(t, reference: np.ndarray) -> np.ndarray:
        """Return a valid, strictly increasing time vector."""
        if t is None:
            return np.arange(reference.size, dtype=float)
        t = np.asarray(t, dtype=float)
        if t.shape != reference.shape or np.any(np.diff(t) <= 0):
            raise ValueError("t must be strictly increasing and match the data length")
        return t

    def _optimize(self, residuals, x0, lb, ub):
        """Dispatch to the configured optimizer; returns (x, nfev, success)."""
        if self.method == "least_squares":
            res = least_squares(residuals, x0, bounds=(lb, ub),
                                max_nfev=self.max_iterations, xtol=self.tolerance,
                                ftol=self.tolerance, gtol=self.tolerance)
            return res.x, int(res.nfev), bool(res.success)

        bounds = list(zip(lb, ub))

        def cost(p):
            r = residuals(p)
            return float(r @ r)

        if self.method == "nelder-mead":
            res = minimize(cost, x0, method="Nelder-Mead", bounds=bounds,
                           options={"maxiter": self.max_iterations,
                                    "xatol": self.tolerance, "fatol": self.tolerance})
            return res.x, int(res.nfev), bool(res.success)

        res = differential_evolution(cost, bounds, maxiter=self.max_iterations,
                                     tol=self.tolerance, seed=0, polish=True)
        return res.x, int(res.nfev), bool(res.success)

    def _fit(self, model_name, names, x0, bounds, rhs, y0, t, observed, i_index, N):
        """Generic ODE fitting routine.

        Args:
            observed: list of (state_index, observed_array) pairs.
            i_index: state index of the infected compartment (for predictions).
        """
        lb = np.array([b[0] for b in bounds], dtype=float)
        ub = np.array([b[1] for b in bounds], dtype=float)
        x0 = np.asarray(x0, dtype=float)
        y0 = np.asarray(y0, dtype=float)
        n_obs = sum(obs.size for _, obs in observed)
        scales = [max(float(np.max(np.abs(obs))), 1.0) for _, obs in observed]

        def simulate(p):
            try:
                sol = solve_ivp(rhs, (t[0], t[-1]), y0, t_eval=t, args=(p, N),
                                method="LSODA", rtol=1e-6, atol=1e-6)
            except (ValueError, RuntimeError) as exc:
                logger.debug("integration failed: %s", exc)
                return None
            if not sol.success or sol.y.shape[1] != t.size:
                return None
            return sol.y.T

        def residuals(p):
            traj = simulate(p)
            if traj is None:
                return np.full(n_obs, PENALTY)
            return np.concatenate([(traj[:, idx] - obs) / sc
                                   for (idx, obs), sc in zip(observed, scales)])

        params, nfev, success = self._optimize(residuals, x0, lb, ub)
        traj = simulate(params)
        if traj is None:
            raise RuntimeError(f"{model_name}: fitted parameters failed to integrate")
        raw = np.concatenate([traj[:, idx] - obs for idx, obs in observed])
        rmse = float(np.sqrt(np.mean(raw ** 2)))
        errors = _standard_errors(residuals, params)
        results = [EstimationResult(name, float(value), float(err))
                   for name, value, err in zip(names, params, errors)]
        logger.info("%s fit: %s (RMSE=%.4f)", model_name,
                    ", ".join(f"{r.parameter_name}={r.fitted_value:.6g}" for r in results),
                    rmse)
        return FitReport(model_name=model_name, method=self.method, results=results,
                         rmse=rmse, nfev=nfev, success=success,
                         predicted_I=traj[:, i_index].copy())


def write_estimation_report(reports, path) -> Path:
    """Write fitted parameters and errors to a text file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Parameter Estimation Results", "=" * 60, ""]
    for report in reports:
        lines += [
            f"Model: {report.model_name}",
            f"Method: {report.method}",
            f"Function evaluations: {report.nfev}",
            f"Converged: {report.success}",
            f"RMSE (observed units): {report.rmse:.6f}",
            "Parameter\tFitted value\tStandard error",
        ]
        for result in report.results:
            lines.append(f"{result.parameter_name}\t{result.fitted_value:.8f}\t"
                         f"{result.error:.8f}")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
