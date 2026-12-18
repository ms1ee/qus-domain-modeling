"""Parameter estimation for SIR and SEIR models fitted to observed data.

Two optimisation strategies are available:
    "least_squares"  - scipy.optimize.least_squares from several starting points
    "nelder_mead"    - global-ish Nelder-Mead search followed by least_squares polish
Standard errors come from the Jacobian at the optimum (J^T J)^-1 * s^2.
"""

import logging
import math
from dataclasses import dataclass, field

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares, minimize

LOGGER = logging.getLogger("parameter_estimation")
SUPPORTED_METHODS = ("least_squares", "nelder_mead")


@dataclass
class EstimationResult:
    """One fitted parameter with its standard error."""
    parameter_name: str
    fitted_value: float
    error: float


@dataclass
class FitOutcome:
    """Result of fitting one model to the observations."""
    model_name: str
    results: list = field(default_factory=list)
    rmse: float = math.nan
    predictions: dict = field(default_factory=dict)


class ParameterEstimator:
    """Fit SIR and SEIR parameters to observed daily counts."""

    def __init__(self, method="least_squares", tolerance=1e-8, max_iterations=500):
        if method not in SUPPORTED_METHODS:
            raise ValueError(f"method must be one of {SUPPORTED_METHODS}, got {method!r}")
        if not tolerance > 0:
            raise ValueError("tolerance must be positive")
        if int(max_iterations) < 1:
            raise ValueError("max_iterations must be at least 1")
        self.method = method
        self.tolerance = float(tolerance)
        self.max_iterations = int(max_iterations)

    @staticmethod
    def _prepare(observations, names):
        """Extract and validate the observed series required for fitting."""
        if observations is None or "time" not in observations:
            raise ValueError("observations must contain a 'time' series")
        time = np.asarray(observations["time"], dtype=float)
        series = {}
        for name in names:
            if observations.get(name) is None:
                raise ValueError(f"observation '{name}' is missing")
            values = np.asarray(observations[name], dtype=float)
            if values.shape != time.shape:
                raise ValueError(f"observation '{name}' has a different length")
            if not np.all(np.isfinite(values)):
                raise ValueError(f"observation '{name}' contains non-finite values")
            series[name] = values
        if time.size < 3:
            raise ValueError("at least three observations are required for fitting")
        return time, series

    def _fit(self, simulate, targets, starts, lower, upper):
        """Minimise scaled residuals between simulated and observed series.

        Returns (best_parameters, standard_errors, rmse, predictions).
        """
        lower = np.asarray(lower, dtype=float)
        upper = np.asarray(upper, dtype=float)
        scale = max(float(np.max(np.abs(t))) for t in targets)
        if scale <= 0:
            scale = 1.0

        def residuals(p):
            predicted = simulate(p)
            res = np.concatenate([(pr - tg) / scale
                                  for pr, tg in zip(predicted, targets)])
            return np.nan_to_num(res, nan=1e3, posinf=1e3, neginf=-1e3)

        best = None
        for x0 in starts:
            start = np.clip(np.asarray(x0, dtype=float), lower, upper)
            try:
                if self.method == "nelder_mead":
                    nm = minimize(
                        lambda p: float(np.sum(residuals(p) ** 2)), start,
                        method="Nelder-Mead", bounds=list(zip(lower, upper)),
                        options={"maxiter": self.max_iterations,
                                 "xatol": self.tolerance,
                                 "fatol": self.tolerance})
                    start = np.clip(nm.x, lower, upper)
                sol = least_squares(
                    residuals, start, bounds=(lower, upper),
                    xtol=self.tolerance, ftol=self.tolerance, gtol=self.tolerance,
                    max_nfev=self.max_iterations)
            except Exception as exc:  # a failed start must not abort the fit
                LOGGER.warning("starting point %s failed: %s", list(x0), exc)
                continue
            if best is None or sol.cost < best.cost:
                best = sol
        if best is None:
            raise RuntimeError("parameter estimation failed for all starting points")

        n_params = best.x.size
        dof = max(best.fun.size - n_params, 1)
        s2 = float(np.sum(best.fun ** 2)) / dof
        try:
            cov = np.linalg.pinv(best.jac.T @ best.jac) * s2
            std_errors = np.sqrt(np.clip(np.diag(cov), 0.0, None))
        except np.linalg.LinAlgError:
            std_errors = np.full(n_params, math.nan)

        predicted = simulate(best.x)
        all_pred = np.concatenate(predicted)
        all_obs = np.concatenate(targets)
        rmse = float(np.sqrt(np.mean((all_pred - all_obs) ** 2)))
        return best.x, std_errors, rmse, predicted

    def fit_sir(self, observations, population):
        """Fit beta and gamma of the SIR model to observed I and R.

        Returns a FitOutcome with beta, gamma and the derived R0 = beta/gamma.
        """
        if population <= 0:
            raise ValueError("population must be positive")
        time, obs = self._prepare(observations, ("I", "R"))
        i0 = max(obs["I"][0], 1.0)
        r0 = max(obs["R"][0], 0.0)
        s0 = max(population - i0 - r0, 0.0)
        y0 = np.array([s0, i0, r0])

        def simulate(p):
            beta, gamma = p

            def rhs(y, _t):
                s, i, _ = y
                infection = beta * s * i / population
                return [-infection, infection - gamma * i, gamma * i]

            sol = odeint(rhs, y0, time)
            return [sol[:, 1], sol[:, 2]]

        starts = [[0.2, 0.05], [0.5, 0.1], [1.0, 0.3]]
        x, se, rmse, predicted = self._fit(
            simulate, [obs["I"], obs["R"]], starts,
            lower=[1e-6, 1e-6], upper=[10.0, 5.0])
        beta, gamma = float(x[0]), float(x[1])
        se_beta, se_gamma = float(se[0]), float(se[1])
        r0_value = beta / gamma
        r0_error = math.sqrt((se_beta / gamma) ** 2
                             + (beta * se_gamma / gamma ** 2) ** 2)
        results = [
            EstimationResult("beta", beta, se_beta),
            EstimationResult("gamma", gamma, se_gamma),
            EstimationResult("R0", r0_value, r0_error),
        ]
        return FitOutcome("SIR", results, rmse, {"I": predicted[0], "R": predicted[1]})

    def fit_seir(self, observations, population):
        """Fit the effective transmission beta, sigma and gamma of the SEIR model.

        The fitted transmission rate is beta * r (contact rate absorbed). Observed
        I and R are used as targets; E(0) comes from the data when available.
        """
        if population <= 0:
            raise ValueError("population must be positive")
        time, obs = self._prepare(observations, ("I", "R"))
        e_series = observations.get("E")
        e0 = max(float(np.asarray(e_series, dtype=float)[0]), 0.0) if e_series is not None else 0.0
        i0 = max(obs["I"][0], 1.0)
        r0 = max(obs["R"][0], 0.0)
        s0 = max(population - e0 - i0 - r0, 0.0)
        y0 = np.array([s0, e0, i0, r0])

        def simulate(p):
            beta, sigma, gamma = p

            def rhs(y, _t):
                s, e, i, _ = y
                force = beta * s * i / population
                return [-force, force - sigma * e, sigma * e - gamma * i, gamma * i]

            sol = odeint(rhs, y0, time)
            return [sol[:, 2], sol[:, 3]]

        starts = [[0.3, 0.1, 0.05], [0.6, 0.2, 0.1], [1.0, 0.5, 0.2]]
        x, se, rmse, predicted = self._fit(
            simulate, [obs["I"], obs["R"]], starts,
            lower=[1e-6, 1e-3, 1e-6], upper=[10.0, 5.0, 5.0])
        beta, sigma, gamma = (float(v) for v in x)
        se_beta, se_sigma, se_gamma = (float(v) for v in se)
        r0_value = beta / gamma
        r0_error = math.sqrt((se_beta / gamma) ** 2
                             + (beta * se_gamma / gamma ** 2) ** 2)
        results = [
            EstimationResult("beta_effective", beta, se_beta),
            EstimationResult("sigma", sigma, se_sigma),
            EstimationResult("gamma", gamma, se_gamma),
            EstimationResult("R0", r0_value, r0_error),
        ]
        return FitOutcome("SEIR", results, rmse,
                          {"I": predicted[0], "R": predicted[1]})


def write_estimation_report(path, fits, metadata):
    """Write fitted parameters, standard errors and RMSE to a text file."""
    import os

    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    lines = ["Parameter estimation results", "=" * 60]
    for key, value in metadata.items():
        lines.append(f"{key}: {value}")
    for fit in fits:
        lines.append("")
        lines.append(f"Model: {fit.model_name}")
        lines.append(f"RMSE on observed I and R (persons): {fit.rmse:.4f}")
        lines.append(f"{'parameter':<20}{'fitted_value':>18}{'std_error':>18}")
        for result in fit.results:
            lines.append(f"{result.parameter_name:<20}{result.fitted_value:>18.6g}"
                         f"{result.error:>18.6g}")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path
