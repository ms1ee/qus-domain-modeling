"""Parameter estimation for SI, SIR and SEIR models fitted to observed data.

Two algorithms are available: a bounded trust-region least-squares fit
(``"least_squares"``) and a bounded Nelder-Mead minimisation of the sum of
squared residuals (``"nelder-mead"``). Parameter standard errors come from
the residual covariance ``s^2 (J^T J)^-1`` at the solution.
"""

import logging
from dataclasses import dataclass, field

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares, minimize

from models.base import check_positive

LOGGER = logging.getLogger(__name__)
SUPPORTED_METHODS = ("least_squares", "nelder-mead")


@dataclass
class ParameterEstimate:
    """One fitted parameter with its estimated standard error."""

    parameter_name: str
    fitted_value: float
    estimation_error: float


@dataclass
class EstimationResult:
    """Fit outcome for one model."""

    model_name: str
    method: str
    estimates: list
    converged: bool
    rmse: float
    fitted_curves: dict = field(default_factory=dict)

    def value(self, name):
        """Return the fitted value of parameter ``name``."""
        for estimate in self.estimates:
            if estimate.parameter_name == name:
                return estimate.fitted_value
        raise KeyError(name)


def _sir_rhs(y, _t, population, beta, gamma):
    s_val, i_val, _ = y
    infection = beta * s_val * i_val / population
    return [-infection, infection - gamma * i_val, gamma * i_val]


def _seir_rhs(y, _t, population, beta, sigma, gamma):
    s_val, e_val, i_val, _ = y
    infection = beta * s_val * i_val / population
    return [-infection, infection - sigma * e_val,
            sigma * e_val - gamma * i_val, gamma * i_val]


def _si_rhs(y, _t, population, rate):
    s_val, i_val = y
    infection = rate * s_val * i_val / population
    return [-infection, infection]


def _prepare_series(days, infected, removed):
    """Return shifted time, infected and removed arrays without NaN."""
    time = np.asarray(days, dtype=float)
    obs_i = np.asarray(infected, dtype=float)
    obs_r = np.asarray(removed, dtype=float)
    if not (len(time) == len(obs_i) == len(obs_r)):
        raise ValueError("days, infected and removed must have equal length")
    mask = np.isfinite(time) & np.isfinite(obs_i) & np.isfinite(obs_r)
    time, obs_i, obs_r = time[mask], obs_i[mask], obs_r[mask]
    if len(time) < 4:
        raise ValueError("at least 4 valid observations are required")
    return time - time[0], obs_i, obs_r


def _rmse(predicted, observed):
    """Root-mean-square error between two arrays."""
    diff = np.asarray(predicted, float) - np.asarray(observed, float)
    return float(np.sqrt(np.mean(diff ** 2)))


def numerical_jacobian(function, x, eps=1e-6):
    """Forward-difference Jacobian of ``function`` at ``x``."""
    x = np.asarray(x, dtype=float)
    f0 = np.asarray(function(x), dtype=float)
    jac = np.empty((f0.size, x.size))
    for j in range(x.size):
        step = eps * max(1.0, abs(x[j]))
        x_step = x.copy()
        x_step[j] += step
        jac[:, j] = (np.asarray(function(x_step)) - f0) / step
    return jac


def covariance_matrix(jac, residual, n_params):
    """Approximate parameter covariance from the Jacobian and residuals."""
    dof = max(residual.size - n_params, 1)
    s2 = float(np.dot(residual, residual)) / dof
    return np.linalg.pinv(jac.T @ jac) * s2


class ParameterEstimator:
    """Fit SI, SIR and SEIR models to observed infected/removed series."""

    def __init__(self, method="least_squares"):
        if method not in SUPPORTED_METHODS:
            raise ValueError(
                f"method must be one of {SUPPORTED_METHODS}, got {method!r}"
            )
        self.method = method
        self.converged = False

    def _minimize(self, residual_fun, x0, lower, upper):
        """Run the chosen optimiser; return (params, covariance, success)."""
        lower = np.asarray(lower, dtype=float)
        upper = np.asarray(upper, dtype=float)
        x0 = np.clip(np.asarray(x0, dtype=float), lower, upper)
        if self.method == "least_squares":
            res = least_squares(
                residual_fun, x0, bounds=(lower, upper),
                method="trf", max_nfev=2000,
            )
            params, residual, jac = res.x, res.fun, res.jac
            success = bool(res.success)
        else:
            def sse(p):
                resid = residual_fun(p)
                return float(np.dot(resid, resid))

            res = minimize(
                sse, x0, method="Nelder-Mead",
                bounds=list(zip(lower, upper)),
                options={"maxiter": 4000, "xatol": 1e-9, "fatol": 1e-14},
            )
            params = res.x
            residual = residual_fun(params)
            jac = numerical_jacobian(residual_fun, params)
            success = bool(res.success)
        self.converged = success
        cov = covariance_matrix(jac, np.asarray(residual), len(x0))
        return params, cov, success

    @staticmethod
    def _errors(cov):
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))

    def fit_si(self, days, infected, population):
        """Fit the SI transmission rate ``k`` (= beta * r) to infected."""
        population = check_positive("population", population)
        time, obs_i, _ = _prepare_series(days, infected, obs_removed(infected))
        i0 = max(obs_i[0], 1.0)
        s0 = max(population - i0, 0.0)

        def simulate(p):
            return odeint(_si_rhs, [s0, i0], time,
                          args=(population, p[0]))

        def residual(p):
            return (simulate(p)[:, 1] - obs_i) / population

        params, cov, ok = self._minimize(residual, [0.1], [1e-6], [10.0])
        sol = simulate(params)
        errors = self._errors(cov)
        estimates = [ParameterEstimate("k_SI", float(params[0]),
                                       float(errors[0]))]
        return EstimationResult(
            "SI", self.method, estimates, ok,
            _rmse(sol[:, 1], obs_i),
            {"S": sol[:, 0], "I": sol[:, 1]},
        )

    def fit_sir(self, days, infected, removed, population):
        """Fit beta and gamma of the SIR model.

        The derived basic reproduction number R0 = beta/gamma is also
        reported with its delta-method standard error.
        """
        population = check_positive("population", population)
        time, obs_i, obs_r = _prepare_series(days, infected, removed)
        i0 = max(obs_i[0], 1.0)
        r0 = max(obs_r[0], 0.0)
        s0 = max(population - i0 - r0, 0.0)

        def simulate(p):
            return odeint(_sir_rhs, [s0, i0, r0], time,
                          args=(population, p[0], p[1]))

        def residual(p):
            sol = simulate(p)
            return np.concatenate([
                (sol[:, 1] - obs_i) / population,
                (sol[:, 2] - obs_r) / population,
            ])

        params, cov, ok = self._minimize(
            residual, [0.2, 0.05], [1e-6, 1e-6], [10.0, 10.0]
        )
        beta, gamma = float(params[0]), float(params[1])
        errors = self._errors(cov)
        grad = np.array([1.0 / gamma, -beta / gamma ** 2])
        r0_error = float(np.sqrt(max(grad @ cov @ grad, 0.0)))
        estimates = [
            ParameterEstimate("beta", beta, float(errors[0])),
            ParameterEstimate("gamma", gamma, float(errors[1])),
            ParameterEstimate("R0", beta / gamma, r0_error),
        ]
        sol = simulate(params)
        return EstimationResult(
            "SIR", self.method, estimates, ok,
            _rmse(sol[:, 1], obs_i),
            {"S": sol[:, 0], "I": sol[:, 1], "R": sol[:, 2]},
        )

    def fit_seir(self, days, infected, removed, population,
                 initial_exposed=0.0):
        """Fit beta, sigma and gamma of the SEIR model (fit on I and R).

        Note that beta here is the combined rate beta * r.
        """
        population = check_positive("population", population)
        time, obs_i, obs_r = _prepare_series(days, infected, removed)
        i0 = max(obs_i[0], 1.0)
        r0 = max(obs_r[0], 0.0)
        e0 = max(float(initial_exposed), 0.0)
        s0 = max(population - e0 - i0 - r0, 0.0)

        def simulate(p):
            return odeint(_seir_rhs, [s0, e0, i0, r0], time,
                          args=(population, p[0], p[1], p[2]))

        def residual(p):
            sol = simulate(p)
            return np.concatenate([
                (sol[:, 2] - obs_i) / population,
                (sol[:, 3] - obs_r) / population,
            ])

        params, cov, ok = self._minimize(
            residual, [0.3, 0.1, 0.1], [1e-6, 1e-3, 1e-6], [10.0, 5.0, 10.0]
        )
        errors = self._errors(cov)
        names = ("beta", "sigma", "gamma")
        estimates = [
            ParameterEstimate(name, float(params[k]), float(errors[k]))
            for k, name in enumerate(names)
        ]
        sol = simulate(params)
        return EstimationResult(
            "SEIR", self.method, estimates, ok,
            _rmse(sol[:, 2], obs_i),
            {"S": sol[:, 0], "E": sol[:, 1], "I": sol[:, 2],
             "R": sol[:, 3]},
        )

    def fit_all(self, days, infected, removed, population,
                initial_exposed=0.0):
        """Fit SI, SIR and SEIR; failing models are logged and skipped.

        Returns
        -------
        dict
            Mapping model name ("SI", "SIR", "SEIR") to EstimationResult.
        """
        results = {}
        fitters = {
            "SI": lambda: self.fit_si(days, infected, population),
            "SIR": lambda: self.fit_sir(days, infected, removed, population),
            "SEIR": lambda: self.fit_seir(days, infected, removed,
                                          population, initial_exposed),
        }
        for name, fitter in fitters.items():
            try:
                results[name] = fitter()
                LOGGER.info("fitted %s (converged=%s)", name,
                            results[name].converged)
            except Exception as exc:  # noqa: BLE001
                LOGGER.warning("fitting %s failed: %s", name, exc)
        return results


def obs_removed(infected):
    """Placeholder removed series used by single-series fits (zeros)."""
    return np.zeros(len(infected), dtype=float)
