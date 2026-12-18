"""Parameter estimation for the SIR and SEIR models using observed data.

Fitting is performed with ``scipy.optimize.least_squares`` (trust-region
reflective method, bounded parameters) from several starting points. Standard
errors come from the Gauss-Newton covariance approximation at the optimum.
"""

from dataclasses import dataclass

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares

from report import write_text
from validation import check_number


@dataclass
class ParameterEstimate:
    """A fitted parameter with its standard error."""

    parameterName: str
    fittedValue: float
    error: float


def _as_series(name, values, expected_length=None):
    """Convert input to a finite 1-D float array."""
    arr = np.asarray(values, dtype=float).ravel()
    if arr.size < 5:
        raise ValueError(f"{name} needs at least 5 observations, got {arr.size}")
    if expected_length is not None and arr.size != expected_length:
        raise ValueError(f"{name} has length {arr.size}, expected {expected_length}")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contains non-finite values")
    return arr


class ParameterEstimator:
    """Fit SIR and SEIR parameters to daily compartment data."""

    BOUNDS_LOW = 1e-8
    BOUNDS_HIGH = 10.0

    def __init__(self, population, algorithm="least_squares"):
        self.population = check_number("population", population, 0.0, strict_minimum=True)
        self.algorithm = str(algorithm)
        self.convergenceStatus = False
        self.estimates = []
        self.cost = None

    def _standard_errors(self, result):
        """Standard errors from the Jacobian at the solution."""
        jac = result.jac
        dof = max(result.fun.size - result.x.size, 1)
        s2 = 2.0 * result.cost / dof
        try:
            cov = np.linalg.pinv(jac.T @ jac) * s2
            return np.sqrt(np.abs(np.diag(cov)))
        except (np.linalg.LinAlgError, ValueError):
            return np.full(result.x.size, np.nan)

    def _multi_start_fit(self, residual, starts, names):
        """Run least squares from each start and keep the best fit."""
        bounds = ([self.BOUNDS_LOW] * len(names), [self.BOUNDS_HIGH] * len(names))
        best = None
        for x0 in starts:
            try:
                res = least_squares(
                    residual,
                    x0=np.asarray(x0, dtype=float),
                    bounds=bounds,
                    method="trf",
                    max_nfev=500,
                )
            except (ValueError, FloatingPointError, OverflowError):
                continue
            if best is None or res.cost < best.cost:
                best = res
        if best is None:
            self.convergenceStatus = False
            self.estimates = [ParameterEstimate(n, float("nan"), float("nan")) for n in names]
            return self.estimates
        self.convergenceStatus = bool(best.success) and bool(np.all(np.isfinite(best.x)))
        self.cost = float(best.cost)
        errors = self._standard_errors(best)
        self.estimates = [
            ParameterEstimate(names[i], float(best.x[i]), float(errors[i]))
            for i in range(len(names))
        ]
        return self.estimates

    def fit_sir(self, observed_I, observed_R):
        """Estimate beta and gamma of the SIR model from I(t) and R(t) data.

        Returns a list of ParameterEstimate objects.
        """
        i_obs = _as_series("observed_I", observed_I)
        r_obs = _as_series("observed_R", observed_R, i_obs.size)
        n_pop = self.population
        scale = max(float(np.max(np.abs(i_obs))), float(np.max(np.abs(r_obs))), 1.0)
        i0, r0 = float(i_obs[0]), float(r_obs[0])
        s0 = n_pop - i0 - r0
        if s0 < 0:
            raise ValueError("initial I + R exceed the population")
        t = np.arange(i_obs.size, dtype=float)

        def simulate(params):
            beta, gamma = params

            def rhs(y, _t):
                s, i, _r = y
                new = beta * s * i / n_pop
                return [-new, new - gamma * i, gamma * i]

            sol = odeint(rhs, [s0, i0, r0], t)
            return sol[:, 1], sol[:, 2]

        def residual(params):
            pred_i, pred_r = simulate(params)
            return np.concatenate([(pred_i - i_obs) / scale, (pred_r - r_obs) / scale])

        starts = [(0.1, 0.05), (0.3, 0.1), (0.6, 0.2)]
        return self._multi_start_fit(residual, starts, ["beta", "gamma"])

    def fit_seir(self, observed_E, observed_I, observed_R):
        """Estimate beta, sigma and gamma of the SEIR model from E, I, R data.

        Returns a list of ParameterEstimate objects.
        """
        e_obs = _as_series("observed_E", observed_E)
        i_obs = _as_series("observed_I", observed_I, e_obs.size)
        r_obs = _as_series("observed_R", observed_R, e_obs.size)
        n_pop = self.population
        scale = max(
            float(np.max(np.abs(e_obs))),
            float(np.max(np.abs(i_obs))),
            float(np.max(np.abs(r_obs))),
            1.0,
        )
        e0, i0, r0 = float(e_obs[0]), float(i_obs[0]), float(r_obs[0])
        s0 = n_pop - e0 - i0 - r0
        if s0 < 0:
            raise ValueError("initial E + I + R exceed the population")
        y0 = [s0, e0, i0, r0]
        t = np.arange(e_obs.size, dtype=float)

        def simulate(params):
            beta, sigma, gamma = params

            def rhs(y, _t):
                s, e, i, _r = y
                new = beta * s * i / n_pop
                return [-new, new - sigma * e, sigma * e - gamma * i, gamma * i]

            sol = odeint(rhs, y0, t)
            return sol[:, 1], sol[:, 2], sol[:, 3]

        def residual(params):
            pred_e, pred_i, pred_r = simulate(params)
            return np.concatenate(
                [(pred_e - e_obs) / scale, (pred_i - i_obs) / scale, (pred_r - r_obs) / scale]
            )

        starts = [(0.1, 0.1, 0.05), (0.3, 0.2, 0.1), (0.6, 0.3, 0.2)]
        return self._multi_start_fit(residual, starts, ["beta", "sigma", "gamma"])


def write_parameter_file(path, results):
    """Write the parameter estimation report.

    Args:
        path: output file path.
        results: dict mapping model name to (estimates, converged) tuples.
    """
    lines = ["Parameter estimation results", "=" * 60, ""]
    for model_name, (estimates, converged) in results.items():
        lines.append(f"Model: {model_name}")
        lines.append(f"Convergence: {'yes' if converged else 'no'}")
        lines.append(
            f"{'parameter':<12}{'fitted_value':>18}{'std_error':>18}{'relative_error':>18}"
        )
        for est in estimates:
            if np.isfinite(est.fittedValue) and est.fittedValue != 0:
                rel = abs(est.error / est.fittedValue)
            else:
                rel = float("nan")
            lines.append(
                f"{est.parameterName:<12}{est.fittedValue:>18.8g}"
                f"{est.error:>18.8g}{rel:>18.8g}"
            )
        lines.append("")
    return write_text(path, lines)
