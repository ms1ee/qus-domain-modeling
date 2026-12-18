"""Parameter estimation for the SIR and SEIR models against real data.

Two optimisers are used for every model:
- ``scipy.optimize.least_squares`` (trust-region reflective) from several starting points;
- ``scipy.optimize.minimize`` with the Nelder-Mead simplex, started from the
  least-squares solution.

Standard errors are obtained from the numerical Jacobian of the residuals:
``cov = s^2 (J^T J)^-1`` with ``s^2`` the residual variance.
"""

import logging
from dataclasses import dataclass

import numpy as np
from scipy.optimize import least_squares, minimize

from models.base import integrate_daily

logger = logging.getLogger(__name__)

PENALTY = 1e3


@dataclass
class ParameterEstimationResult:
    """One fitted parameter with its standard error and method."""

    parameterName: str
    fittedValue: float
    estimationError: float
    method: str
    model: str = ""
    rmse: float = float("nan")


def _standard_errors(residual_fn, params, step=1e-6):
    """Approximate standard errors from a central-difference Jacobian."""
    params = np.asarray(params, dtype=float)
    base = residual_fn(params)
    count_obs = base.size
    count_par = params.size
    jacobian = np.zeros((count_obs, count_par))
    for index in range(count_par):
        delta = step * max(abs(params[index]), 1e-3)
        plus = params.copy()
        minus = params.copy()
        plus[index] += delta
        minus[index] -= delta
        jacobian[:, index] = (residual_fn(plus) - residual_fn(minus)) / (2.0 * delta)
    dof = max(count_obs - count_par, 1)
    variance = float(base @ base) / dof
    try:
        covariance = variance * np.linalg.pinv(jacobian.T @ jacobian)
        return np.sqrt(np.clip(np.diag(covariance), 0.0, None))
    except (np.linalg.LinAlgError, ValueError):
        return np.full(count_par, np.nan)


class EpidemicParameterEstimator:
    """Fits SIR and SEIR parameters to observed active-infected and removed series."""

    def __init__(self, population, observed_infectious, observed_recovered, initial_exposed=0.0):
        """Create the estimator.

        Parameters
        ----------
        population : float
            Total population N.
        observed_infectious : sequence of float
            Daily active infected counts (day 0 first).
        observed_recovered : sequence of float
            Daily cumulative removed counts (deaths + recoveries).
        initial_exposed : float
            Initial exposed count used by the SEIR fit.
        """
        self.population = float(population)
        self.obs_I = np.asarray(observed_infectious, dtype=float)
        self.obs_R = np.asarray(observed_recovered, dtype=float)
        if self.obs_I.size < 3 or self.obs_I.size != self.obs_R.size:
            raise ValueError("observed series must have equal lengths of at least 3 points")
        if not (np.all(np.isfinite(self.obs_I)) and np.all(np.isfinite(self.obs_R))):
            raise ValueError("observed series contain non-finite values")
        self.days = int(self.obs_I.size - 1)
        self.I0 = float(self.obs_I[0])
        self.R0 = float(self.obs_R[0])
        self.E0 = float(initial_exposed)
        if self.population - self.E0 - self.I0 - self.R0 < 0:
            raise ValueError("initial conditions exceed the population")
        self.scale = max(1.0, float(np.max(self.obs_I)), float(np.max(self.obs_R)))
        self.fitted = {}
        self.results = []

    # ------------------------------------------------------------------
    # residual functions
    # ------------------------------------------------------------------
    def _sir_residuals(self, params):
        beta, gamma = params
        population = self.population

        def rhs(_t, y):
            s_val, i_val, _r_val = y
            new = beta * s_val * i_val / population
            return [-new, new - gamma * i_val, gamma * i_val]

        initial = [population - self.I0 - self.R0, self.I0, self.R0]
        try:
            trajectory = integrate_daily(rhs, initial, self.days, 1.0)
        except (RuntimeError, ValueError, FloatingPointError):
            return np.full(2 * (self.days + 1), PENALTY)
        return np.concatenate(
            ((trajectory[:, 1] - self.obs_I) / self.scale,
             (trajectory[:, 2] - self.obs_R) / self.scale)
        )

    def _seir_residuals(self, params):
        beta, sigma, gamma = params
        population = self.population

        def rhs(_t, y):
            s_val, e_val, i_val, _r_val = y
            force = beta * s_val * i_val / population
            return [-force, force - sigma * e_val, sigma * e_val - gamma * i_val, gamma * i_val]

        initial = [population - self.E0 - self.I0 - self.R0, self.E0, self.I0, self.R0]
        try:
            trajectory = integrate_daily(rhs, initial, self.days, 1.0)
        except (RuntimeError, ValueError, FloatingPointError):
            return np.full(2 * (self.days + 1), PENALTY)
        return np.concatenate(
            ((trajectory[:, 2] - self.obs_I) / self.scale,
             (trajectory[:, 3] - self.obs_R) / self.scale)
        )

    # ------------------------------------------------------------------
    # fitting machinery
    # ------------------------------------------------------------------
    def _fit_model(self, residual_fn, starts, lower, upper, names, model):
        lower = np.asarray(lower, dtype=float)
        upper = np.asarray(upper, dtype=float)
        best = None
        for start in starts:
            try:
                candidate = least_squares(
                    residual_fn,
                    np.asarray(start, dtype=float),
                    bounds=(lower, upper),
                    method="trf",
                    max_nfev=500,
                )
            except (ValueError, RuntimeError) as exc:
                logger.warning("%s least-squares start %s failed: %s", model, start, exc)
                continue
            if best is None or candidate.cost < best.cost:
                best = candidate
        if best is None:
            raise RuntimeError(f"{model} least-squares fit failed for every starting point")

        ls_params = np.clip(best.x, lower, upper)

        def objective(params):
            if np.any(params < lower) or np.any(params > upper):
                return 1e12
            residuals = residual_fn(params)
            return float(residuals @ residuals)

        simplex = minimize(
            objective,
            ls_params,
            method="Nelder-Mead",
            options={"maxiter": 4000, "xatol": 1e-9, "fatol": 1e-12},
        )
        nm_params = np.clip(simplex.x, lower, upper)

        output = []
        for method_name, params in (("least_squares (TRF)", ls_params), ("Nelder-Mead", nm_params)):
            residuals = residual_fn(params)
            errors = _standard_errors(residual_fn, params)
            rmse = float(np.sqrt(np.mean(residuals ** 2))) * self.scale
            for name, value, error in zip(names, params, errors):
                output.append(
                    ParameterEstimationResult(
                        parameterName=name,
                        fittedValue=float(value),
                        estimationError=float(error),
                        method=method_name,
                        model=model,
                        rmse=rmse,
                    )
                )
        self.fitted[model] = {name: float(value) for name, value in zip(names, ls_params)}
        logger.info("%s fitted (least squares): %s", model, self.fitted[model])
        return output

    def fit_sir(self):
        """Estimate beta and gamma of the SIR model."""
        starts = [(0.05, 0.1), (0.2, 0.1), (0.5, 0.2), (0.1, 0.05)]
        return self._fit_model(
            self._sir_residuals, starts, (0.0, 0.0), (5.0, 5.0), ("beta", "gamma"), "SIR"
        )

    def fit_seir(self):
        """Estimate beta, sigma and gamma of the SEIR model."""
        starts = [(0.2, 0.1, 0.1), (0.5, 0.2, 0.2), (0.1, 0.2, 0.1)]
        return self._fit_model(
            self._seir_residuals,
            starts,
            (0.0, 0.0, 0.0),
            (5.0, 5.0, 5.0),
            ("beta", "sigma", "gamma"),
            "SEIR",
        )

    def fit_all(self):
        """Fit both models and return the combined list of results."""
        self.results = self.fit_sir() + self.fit_seir()
        return self.results


def write_estimation_report(path, results, meta_lines):
    """Write fitted values, standard errors and RMSE to a text file."""
    from config import write_lines

    lines = ["Parameter estimation results", "=" * 40]
    lines.extend(meta_lines)
    lines.append("")
    models = []
    for result in results:
        if result.model not in models:
            models.append(result.model)
    for model in models:
        lines.append(f"Model: {model}")
        for result in results:
            if result.model != model:
                continue
            lines.append(
                f"  [{result.method}] {result.parameterName} = {result.fittedValue:.6g}"
                f"  (standard error = {result.estimationError:.4g}, RMSE = {result.rmse:.4g})"
            )
        lines.append("")
    write_lines(path, lines)
    return path
