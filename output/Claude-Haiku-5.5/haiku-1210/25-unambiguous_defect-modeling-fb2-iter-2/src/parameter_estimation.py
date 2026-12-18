"""Parameter estimation for the SIR and SEIR models using Hubei COVID-19 data.

Two estimation algorithms are used:
  * multi-start bounded least squares (scipy.optimize.least_squares);
  * Nelder-Mead simplex minimisation of the sum of squared residuals.
The solution with the smaller residual sum of squares is reported. Standard
errors come from the Gauss-Newton covariance approximation using a
finite-difference Jacobian of the residuals.
"""

import logging
from dataclasses import dataclass, field

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares, minimize

logger = logging.getLogger(__name__)

PENALTY = 1.0e3
LOWER_BOUND = 1e-6
UPPER_BOUND = 10.0
SIR_STARTS = ([0.3, 0.1], [0.6, 0.2], [1.5, 0.3])
SEIR_STARTS = ([0.5, 0.2, 0.1], [1.0, 0.3, 0.1], [0.3, 0.15, 0.05])


@dataclass
class ParameterEstimate:
    """A fitted parameter with its standard error and method."""

    parameter_name: str
    fitted_value: float
    error: float
    method: str


@dataclass
class EstimationResult:
    """Outcome of fitting one model."""

    model_name: str
    state_names: tuple
    estimates: list
    sse: float
    basic_reproduction_number: float
    trajectory: np.ndarray
    method: str
    candidates: list = field(default_factory=list)


def _solve(rhs, initial, n_days, args):
    """Solve an ODE on daily grid; return None if integration fails."""
    t_eval = np.arange(n_days + 1, dtype=float)
    try:
        sol = solve_ivp(rhs, (0.0, float(n_days)), initial, t_eval=t_eval,
                        args=args, method="LSODA", rtol=1e-6, atol=1e-6)
    except (ValueError, RuntimeError, FloatingPointError):
        return None
    if not sol.success or sol.y.shape[1] != n_days + 1 or not np.all(np.isfinite(sol.y)):
        return None
    return sol.y


def sir_rhs(t, y, beta, gamma, population):
    """Right-hand side of the SIR system."""
    S, I, R = y
    new_infections = beta * S * I / population
    return [-new_infections, new_infections - gamma * I, gamma * I]


def seir_rhs(t, y, beta_eff, sigma, gamma, population):
    """Right-hand side of the SEIR system (beta_eff = beta * r)."""
    S, E, I, R = y
    new_infections = beta_eff * S * I / population
    return [-new_infections, new_infections - sigma * E,
            sigma * E - gamma * I, gamma * I]


def simulate_sir(params, initial, n_days, population):
    """Simulate SIR; returns array (3, n_days+1) with rows S, I, R or None."""
    beta, gamma = float(params[0]), float(params[1])
    return _solve(sir_rhs, initial, n_days, (beta, gamma, population))


def simulate_seir(params, initial, n_days, population):
    """Simulate SEIR; returns array (4, n_days+1) with rows S, E, I, R or None."""
    beta_eff, sigma, gamma = float(params[0]), float(params[1]), float(params[2])
    return _solve(seir_rhs, initial, n_days, (beta_eff, sigma, gamma, population))


class _ResidualFunction:
    """Scaled residuals between simulated and observed trajectories."""

    def __init__(self, simulate, observations):
        self.simulate = simulate
        self.observations = observations
        self.n_residuals = sum(len(obs) for _, obs, _ in observations)

    def __call__(self, params):
        trajectory = self.simulate(params)
        if trajectory is None:
            return np.full(self.n_residuals, PENALTY)
        return np.concatenate([
            (trajectory[idx] - obs) / scale for idx, obs, scale in self.observations
        ])


def _standard_errors(residual, x):
    """Approximate standard errors from the Jacobian of the residuals."""
    base = residual(x)
    n, p = base.size, x.size
    jac = np.empty((n, p))
    for j in range(p):
        step = 1e-6 * max(abs(x[j]), 1e-3)
        x_step = x.copy()
        x_step[j] += step
        jac[:, j] = (residual(x_step) - base) / step
    dof = max(n - p, 1)
    sigma2 = float(np.sum(base ** 2)) / dof
    try:
        covariance = sigma2 * np.linalg.pinv(jac.T @ jac)
    except np.linalg.LinAlgError:
        return np.full(p, np.nan)
    return np.sqrt(np.clip(np.diag(covariance), 0.0, None))


def _fit_parameters(residual, starts, lower, upper):
    """Run multi-start least squares followed by Nelder-Mead refinement.

    Returns:
        (x, method, candidates) where candidates is a list of (method, SSE).
    """
    best = None
    for start in starts:
        try:
            fit = least_squares(residual, np.asarray(start, dtype=float),
                                bounds=(lower, upper), method="trf",
                                x_scale="jac", max_nfev=500)
        except (ValueError, FloatingPointError, np.linalg.LinAlgError) as exc:
            logger.warning("least_squares from %s failed: %s", start, exc)
            continue
        if best is None or fit.cost < best.cost:
            best = fit
    if best is None:
        raise RuntimeError("least-squares fitting failed for all starting points")

    ls_x = np.clip(best.x, lower, upper)
    ls_sse = float(np.sum(residual(ls_x) ** 2))
    simplex = minimize(lambda x: float(np.sum(residual(x) ** 2)), ls_x,
                       method="Nelder-Mead", bounds=list(zip(lower, upper)),
                       options={"maxiter": 2000, "xatol": 1e-9, "fatol": 1e-9})
    nm_x = np.clip(simplex.x, lower, upper)
    nm_sse = float(np.sum(residual(nm_x) ** 2))
    candidates = [("least_squares", ls_sse), ("nelder_mead", nm_sse)]
    if nm_sse < ls_sse:
        return nm_x, "nelder_mead", candidates
    return ls_x, "least_squares", candidates


def _scale(values):
    """Normalisation factor for a series (at least 1)."""
    return max(float(np.max(np.abs(values))), 1.0)


class ParameterEstimator:
    """Fits SIR and SEIR models to standardized daily data."""

    def __init__(self, daily, population):
        required = ("S", "E", "I", "R")
        missing = [c for c in required if c not in daily.columns]
        if missing:
            raise ValueError(f"daily data lacks columns: {missing}")
        if population <= 0:
            raise ValueError("population must be positive")
        self.daily = daily.reset_index(drop=True)
        self.population = float(population)
        self.n_days = len(self.daily) - 1
        if self.n_days < 2:
            raise ValueError("at least three days of data are required")

    def _series(self, column):
        return self.daily[column].to_numpy(dtype=float)

    def _estimate(self, model_name, state_names, simulate, observations,
                  param_names, starts, r0_func):
        """Shared fitting routine for all models."""
        residual = _ResidualFunction(simulate, observations)
        lower = np.full(len(param_names), LOWER_BOUND)
        upper = np.full(len(param_names), UPPER_BOUND)
        x, method, candidates = _fit_parameters(residual, starts, lower, upper)
        trajectory = simulate(x)
        if trajectory is None:
            raise RuntimeError(f"{model_name} integration failed at the fitted parameters")
        sse = float(np.sum(residual(x) ** 2))
        errors = _standard_errors(residual, x)
        estimates = [
            ParameterEstimate(name, float(value), float(error), method)
            for name, value, error in zip(param_names, x, errors)
        ]
        return EstimationResult(model_name, tuple(state_names), estimates, sse,
                                float(r0_func(x)), trajectory, method, candidates)

    def fit_sir(self):
        """Fit beta and gamma of the SIR model to I and R."""
        S, I, R = self._series("S"), self._series("I"), self._series("R")
        initial = np.array([S[0], I[0], R[0]], dtype=float)
        n_days, population = self.n_days, self.population

        def simulate(params):
            return simulate_sir(params, initial, n_days, population)

        observations = [(1, I, _scale(I)), (2, R, _scale(R))]
        return self._estimate(
            "SIR", ("S", "I", "R"), simulate, observations,
            ["beta", "gamma"], SIR_STARTS,
            lambda x: x[0] / x[1] if x[1] > 0 else float("inf"),
        )

    def fit_seir(self):
        """Fit beta_eff (= beta*r), sigma and gamma of the SEIR model to I and R."""
        S, E = self._series("S"), self._series("E")
        I, R = self._series("I"), self._series("R")
        initial = np.array([S[0], E[0], I[0], R[0]], dtype=float)
        n_days, population = self.n_days, self.population

        def simulate(params):
            return simulate_seir(params, initial, n_days, population)

        observations = [(2, I, _scale(I)), (3, R, _scale(R))]
        return self._estimate(
            "SEIR", ("S", "E", "I", "R"), simulate, observations,
            ["beta_eff", "sigma", "gamma"], SEIR_STARTS,
            lambda x: x[0] / x[2] if x[2] > 0 else float("inf"),
        )

    def fit_all(self):
        """Fit every model; failures are logged and the model is skipped.

        Returns:
            dict mapping model name to EstimationResult.
        """
        results = {}
        for name, method in (("SIR", self.fit_sir), ("SEIR", self.fit_seir)):
            try:
                results[name] = method()
            except (RuntimeError, ValueError, FloatingPointError) as exc:
                logger.error("%s parameter estimation failed: %s", name, exc)
        return results


def write_estimation_report(results, population, path):
    """Write fitted parameters and errors to a text file."""
    import os
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    lines = [
        "Parameter estimation results",
        "Data source: Hubei Province COVID-19 data (data/epidemic_data.xlsx)",
        f"Population N = {population:,.0f}",
        "",
    ]
    for name, result in results.items():
        lines.append(f"Model: {name}")
        lines.append(f"Selected method: {result.method}")
        lines.append(f"Fitted states: {', '.join(result.state_names)}")
        lines.append(f"Sum of squared scaled residuals (SSE): {result.sse:.6g}")
        lines.append(f"Basic reproduction number R0: {result.basic_reproduction_number:.4f}")
        lines.append("parameter, fitted_value, standard_error, method")
        for est in result.estimates:
            lines.append(f"{est.parameter_name}, {est.fitted_value:.6g}, "
                         f"{est.error:.6g}, {est.method}")
        candidate_text = ", ".join(f"{m}={s:.6g}" for m, s in result.candidates)
        lines.append(f"Candidate methods (method=SSE): {candidate_text}")
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path
