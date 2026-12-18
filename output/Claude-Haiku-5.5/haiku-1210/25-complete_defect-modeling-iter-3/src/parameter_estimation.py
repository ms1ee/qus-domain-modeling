"""Parameter estimation for the SIR and SEIR models by nonlinear least squares."""

import logging
from dataclasses import dataclass

import numpy as np
from scipy.optimize import least_squares

from models.numerics import check_int, check_positive
from models.seir_model import SEIRModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

_PENALTY = 1e6


@dataclass
class EstimationResult:
    """One fitted parameter with its standard error."""

    parameter_name: str
    estimated_value: float
    error: float


@dataclass
class FitOutcome:
    """Full result of fitting one model to the observed data."""

    model_name: str
    results: list
    fitted: np.ndarray
    rmse: float
    converged: bool

    def parameter_dict(self):
        """Return the fitted parameters as a name -> value dict."""
        return {r.parameter_name: r.estimated_value for r in self.results}


class ParameterEstimator:
    """Generic bounded nonlinear least-squares estimator (scipy.optimize.least_squares)."""

    METHODS = ("least_squares",)

    def __init__(self, method="least_squares", max_iterations=500, tolerance=1e-10):
        if method not in self.METHODS:
            raise ValueError(f"unsupported estimation method {method!r}")
        self.method = method
        self.max_iterations = check_int("max_iterations", max_iterations, minimum=1)
        self.tolerance = check_positive("tolerance", tolerance)
        self.fitted = None
        self.rmse = None
        self.converged = False

    def fit(self, simulate, observed, parameter_names, initial_guess, lower_bounds, upper_bounds):
        """Fit parameters so that ``simulate(params)`` matches ``observed``.

        ``simulate`` receives a dict of parameters and returns an array shaped like
        ``observed`` (rows = time points, columns = observed series). Residuals are
        scaled per column. Standard errors come from the Jacobian at the optimum.
        """
        observed = np.asarray(observed, dtype=float)
        if observed.ndim == 1:
            observed = observed.reshape(-1, 1)
        names = list(parameter_names)
        if observed.size <= len(names):
            raise ValueError("not enough observations for the number of parameters")
        if not np.all(np.isfinite(observed)):
            raise ValueError("observed data contain non-finite values")
        scale = np.maximum(np.max(np.abs(observed), axis=0), 1.0)

        def residuals(x):
            try:
                predicted = np.asarray(simulate(dict(zip(names, x))), dtype=float)
            except ValueError:
                return np.full(observed.size, _PENALTY)
            if predicted.shape != observed.shape or not np.all(np.isfinite(predicted)):
                return np.full(observed.size, _PENALTY)
            return ((predicted - observed) / scale).ravel()

        result = least_squares(
            residuals,
            np.asarray(initial_guess, dtype=float),
            bounds=(np.asarray(lower_bounds, dtype=float), np.asarray(upper_bounds, dtype=float)),
            method="trf",
            max_nfev=self.max_iterations,
            xtol=self.tolerance,
            ftol=self.tolerance,
            gtol=self.tolerance,
        )

        dof = max(observed.size - len(names), 1)
        jac = result.jac
        cov = np.linalg.pinv(jac.T @ jac) * (2.0 * result.cost / dof)
        errors = np.sqrt(np.clip(np.diag(cov), 0.0, None))

        params = dict(zip(names, result.x))
        fitted = np.asarray(simulate(params), dtype=float)
        self.fitted = fitted
        self.rmse = float(np.sqrt(np.mean((fitted - observed) ** 2)))
        self.converged = bool(result.success)
        if not self.converged:
            logger.warning("Estimation did not fully converge: %s", result.message)
        return [EstimationResult(name, float(value), float(err))
                for name, value, err in zip(names, result.x, errors)]


def estimate_sir_parameters(infected, recovered, population, estimator=None):
    """Fit beta and gamma of the SIR model to daily infected and recovered data."""
    infected = np.asarray(infected, dtype=float)
    recovered = np.asarray(recovered, dtype=float)
    n = infected.size
    if recovered.size != n:
        raise ValueError("infected and recovered series must have the same length")
    observed = np.column_stack([infected, recovered])
    i_init = float(infected[0])
    r_init = float(recovered[0])
    s_init = float(population) - i_init - r_init
    if s_init < 0:
        raise ValueError("initial infected and recovered exceed the population")

    def simulate(params):
        model = SIRModel({
            "N": population, "beta": params["beta"], "gamma": params["gamma"],
            "S0": s_init, "I0": i_init, "R0": r_init, "days": n - 1, "dt": 1.0,
        })
        res = model.run_simulation()
        return np.column_stack([res["I"], res["R"]])

    est = estimator or ParameterEstimator()
    results = est.fit(simulate, observed, ["beta", "gamma"], [0.3, 0.1],
                      [1e-4, 1e-4], [5.0, 5.0])
    return FitOutcome("SIR", results, est.fitted, est.rmse, est.converged)


def estimate_seir_parameters(exposed, infected, recovered, population, estimator=None):
    """Fit beta, sigma and gamma of the SEIR model to daily infected and recovered data.

    The exposed series provides the initial condition E0 only.
    """
    exposed = np.asarray(exposed, dtype=float)
    infected = np.asarray(infected, dtype=float)
    recovered = np.asarray(recovered, dtype=float)
    n = infected.size
    if exposed.size != n or recovered.size != n:
        raise ValueError("exposed, infected and recovered series must have the same length")
    observed = np.column_stack([infected, recovered])
    e_init = float(exposed[0])
    i_init = float(infected[0])
    r_init = float(recovered[0])
    s_init = float(population) - e_init - i_init - r_init
    if s_init < 0:
        raise ValueError("initial compartments exceed the population")

    def simulate(params):
        model = SEIRModel({
            "N": population, "beta": params["beta"], "sigma": params["sigma"],
            "gamma": params["gamma"], "S0": s_init, "E0": e_init, "I0": i_init,
            "R0": r_init, "days": n - 1, "dt": 1.0,
        })
        res = model.run_simulation()
        return np.column_stack([res["I"], res["R"]])

    est = estimator or ParameterEstimator()
    results = est.fit(simulate, observed, ["beta", "sigma", "gamma"], [0.3, 0.2, 0.1],
                      [1e-4, 1e-3, 1e-4], [5.0, 5.0, 5.0])
    return FitOutcome("SEIR", results, est.fitted, est.rmse, est.converged)


def write_estimation_report(path, outcomes):
    """Write the fitted parameters, standard errors and fit quality to a text file."""
    lines = [
        "Parameter estimation results",
        "Observed data: daily active infected (I) and removed/recovered (R) for Hubei Province",
        "Method: bounded nonlinear least squares (scipy.optimize.least_squares)",
        "",
    ]
    for outcome in outcomes:
        lines.append(f"Model: {outcome.model_name}")
        for result in outcome.results:
            lines.append(f"  {result.parameter_name} = {result.estimated_value:.6g} "
                         f"(standard error {result.error:.3g})")
        params = outcome.parameter_dict()
        if "beta" in params and "gamma" in params and params["gamma"] > 0:
            lines.append(f"  R0 = beta/gamma = {params['beta'] / params['gamma']:.4f}")
        lines.append(f"  RMSE of fitted I and R = {outcome.rmse:.4f}")
        lines.append(f"  Converged = {outcome.converged}")
        lines.append("")
    path = _ensure_parent(path)
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def _ensure_parent(path):
    from pathlib import Path
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path
