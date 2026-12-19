"""Least-squares parameter estimation for the SI, SIR and SEIR models.

The fits use ``scipy.optimize.least_squares`` with bounds. Standard errors
come from the Jacobian at the solution: cov = s^2 (J^T J)^-1 with
s^2 = 2 * cost / (m - n).
"""

import logging
from dataclasses import dataclass

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

from config import write_text_lines

LOGGER = logging.getLogger(__name__)

PENALTY = 1e3


@dataclass
class EstimationResult:
    """A fitted parameter with its estimated standard error."""

    parameter_name: str
    fitted_value: float
    error: float


def _as_series(values, name):
    """Convert to a finite 1-D float array with at least three samples."""
    arr = np.asarray(values, dtype=float).ravel()
    if arr.size < 3:
        raise ValueError(f"{name} needs at least 3 observations")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contains non-finite values")
    return arr


def _standard_errors(result):
    """Approximate standard errors from the Jacobian at the optimum."""
    m, n = result.fun.size, result.x.size
    dof = m - n
    if dof <= 0:
        return np.full(n, np.nan)
    s2 = 2.0 * result.cost / dof
    try:
        cov = np.linalg.pinv(result.jac.T @ result.jac) * s2
    except np.linalg.LinAlgError:
        return np.full(n, np.nan)
    return np.sqrt(np.clip(np.diag(cov), 0.0, None))


class ParameterEstimator:
    """Fit compartment models to observed daily series."""

    def __init__(self, method="trf", max_iterations=500, tolerance=1e-8):
        if method not in ("trf", "dogbox"):
            raise ValueError("method must be 'trf' or 'dogbox'")
        if int(max_iterations) <= 0:
            raise ValueError("max_iterations must be > 0")
        if float(tolerance) <= 0:
            raise ValueError("tolerance must be > 0")
        self.method = method
        self.max_iterations = int(max_iterations)
        self.tolerance = float(tolerance)

    def _solve(self, rhs, y0, t_eval):
        """Integrate an ODE system; return None if the solver fails."""
        try:
            sol = solve_ivp(rhs, (t_eval[0], t_eval[-1]), y0, t_eval=t_eval,
                            method="LSODA", rtol=1e-6, atol=1e-6)
        except (ValueError, ArithmeticError) as exc:
            LOGGER.debug("ODE solver error: %s", exc)
            return None
        if not sol.success or sol.y.shape[1] != t_eval.size:
            return None
        return sol.y

    def _fit(self, residual, x0, lower, upper, names, n_obs):
        """Run the bounded least-squares fit and package the outcome."""
        result = least_squares(
            residual, x0, bounds=(lower, upper), method=self.method,
            max_nfev=self.max_iterations, xtol=self.tolerance,
            ftol=self.tolerance, gtol=self.tolerance,
        )
        errors = _standard_errors(result)
        params = {name: float(value) for name, value in zip(names, result.x)}
        errs = {name: float(value) for name, value in zip(names, errors)}
        results = [EstimationResult(name, params[name], errs[name]) for name in names]
        rmse = float(np.sqrt(np.mean(result.fun ** 2)))
        LOGGER.info("fit finished: %s (rmse %.4g)", params, rmse)
        return {
            "results": results,
            "params": params,
            "errors": errs,
            "success": bool(result.success),
            "rmse": rmse,
            "message": str(result.message),
            "n_obs": int(n_obs),
        }

    def estimate_si(self, observed_cumulative, population):
        """Fit beta of the SI model to cumulative infections."""
        obs = _as_series(observed_cumulative, "observed_cumulative")
        pop = float(population)
        if pop <= 0:
            raise ValueError("population must be positive")
        t_eval = np.arange(obs.size, dtype=float)
        c0 = max(obs[0], 1.0)
        scale = max(float(np.max(np.abs(obs))), 1.0)

        def residual(x):
            beta = x[0]

            def rhs(_, y):
                return [beta * y[0] * (pop - y[0]) / pop]

            sol = self._solve(rhs, [c0], t_eval)
            if sol is None:
                return np.full(obs.size, PENALTY)
            return (sol[0] - obs) / scale

        return self._fit(residual, [0.3], [1e-8], [10.0], ["beta"], obs.size)

    def estimate_sir(self, observed_infectious, observed_recovered, population):
        """Fit beta and gamma of the SIR model to I(t) and R(t)."""
        i_obs = _as_series(observed_infectious, "observed_infectious")
        r_obs = _as_series(observed_recovered, "observed_recovered")
        if i_obs.size != r_obs.size:
            raise ValueError("I and R series must have the same length")
        pop = float(population)
        i0 = max(i_obs[0], 1.0)
        r0 = max(r_obs[0], 0.0)
        s0 = pop - i0 - r0
        if s0 <= 0:
            raise ValueError("initial susceptible count must be positive")
        t_eval = np.arange(i_obs.size, dtype=float)
        scale_i = max(float(np.max(np.abs(i_obs))), 1.0)
        scale_r = max(float(np.max(np.abs(r_obs))), 1.0)

        def residual(x):
            beta, gamma = x

            def rhs(_, y):
                s, i, _r = y
                new = beta * s * i / pop
                return [-new, new - gamma * i, gamma * i]

            sol = self._solve(rhs, [s0, i0, r0], t_eval)
            if sol is None:
                return np.full(2 * i_obs.size, PENALTY)
            return np.concatenate(((sol[1] - i_obs) / scale_i,
                                   (sol[2] - r_obs) / scale_r))

        outcome = self._fit(residual, [0.3, 0.1], [1e-6, 1e-6], [5.0, 2.0],
                            ["beta", "gamma"], 2 * i_obs.size)
        _append_reproduction_number(outcome)
        return outcome

    def estimate_seir(self, observed_exposed, observed_infectious,
                      observed_recovered, population):
        """Fit beta, sigma and gamma of the SEIR model to I(t) and R(t)."""
        e_obs = _as_series(observed_exposed, "observed_exposed")
        i_obs = _as_series(observed_infectious, "observed_infectious")
        r_obs = _as_series(observed_recovered, "observed_recovered")
        if not (e_obs.size == i_obs.size == r_obs.size):
            raise ValueError("E, I and R series must have the same length")
        pop = float(population)
        e0 = max(e_obs[0], 0.0)
        i0 = max(i_obs[0], 1.0)
        r0 = max(r_obs[0], 0.0)
        s0 = pop - e0 - i0 - r0
        if s0 <= 0:
            raise ValueError("initial susceptible count must be positive")
        t_eval = np.arange(i_obs.size, dtype=float)
        scale_i = max(float(np.max(np.abs(i_obs))), 1.0)
        scale_r = max(float(np.max(np.abs(r_obs))), 1.0)

        def residual(x):
            beta, sigma, gamma = x

            def rhs(_, y):
                s, e, i, _r = y
                new = beta * s * i / pop
                return [-new, new - sigma * e, sigma * e - gamma * i, gamma * i]

            sol = self._solve(rhs, [s0, e0, i0, r0], t_eval)
            if sol is None:
                return np.full(2 * i_obs.size, PENALTY)
            return np.concatenate(((sol[2] - i_obs) / scale_i,
                                   (sol[3] - r_obs) / scale_r))

        outcome = self._fit(residual, [0.3, 0.1, 0.1],
                            [1e-6, 1e-3, 1e-6], [5.0, 2.0, 2.0],
                            ["beta", "sigma", "gamma"], 2 * i_obs.size)
        _append_reproduction_number(outcome)
        return outcome


def _append_reproduction_number(outcome):
    """Add R0 = beta / gamma with a first-order (delta-method) error."""
    beta = outcome["params"]["beta"]
    gamma = outcome["params"]["gamma"]
    se_beta = outcome["errors"]["beta"]
    se_gamma = outcome["errors"]["gamma"]
    r0 = beta / gamma if gamma > 0 else float("nan")
    if gamma > 0 and beta > 0 and np.isfinite(se_beta) and np.isfinite(se_gamma):
        err = abs(r0) * np.sqrt((se_beta / beta) ** 2 + (se_gamma / gamma) ** 2)
    else:
        err = float("nan")
    outcome["results"].append(EstimationResult("basic_reproduction_number", float(r0), float(err)))
    outcome["params"]["basic_reproduction_number"] = float(r0)
    outcome["errors"]["basic_reproduction_number"] = float(err)


def write_estimation_report(path, estimates, notes=None):
    """Write fitted values and errors to a text file.

    Parameters
    ----------
    path : str or Path
        Output file (e.g. output/results/parameter_estimation.txt).
    estimates : dict
        Mapping model name -> outcome dict returned by the estimator.
    notes : list[str] or None
        Optional free-text notes appended to the report.

    Returns
    -------
    list[str]
        The lines that were written.
    """
    lines = ["Parameter estimation results", "=" * 40]
    for model_name, outcome in estimates.items():
        lines.append("")
        lines.append(f"Model: {model_name}")
        lines.append(f"  success: {outcome['success']}")
        lines.append(f"  observations: {outcome['n_obs']}")
        lines.append(f"  normalized RMSE: {outcome['rmse']:.6g}")
        for res in outcome["results"]:
            lines.append(f"  {res.parameter_name} = {res.fitted_value:.6g} "
                         f"+/- {res.error:.6g}")
    if notes:
        lines.append("")
        lines.append("Notes:")
        lines.extend(f"  - {note}" for note in notes)
    write_text_lines(path, lines)
    return lines
