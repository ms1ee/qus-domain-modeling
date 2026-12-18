"""Parameter estimation for the SI, SIR and SEIR models fitted to real data.

Each model is fitted with nonlinear least squares (scipy.optimize.least_squares,
trust-region reflective method) from several starting points; the best fit is
kept. Standard errors are derived from the Jacobian at the optimum.
"""

import logging
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import least_squares

from config import write_text_lines
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)


@dataclass
class FitResult:
    """Outcome of fitting one model to observed data."""
    model_name: str
    parameters: dict
    standard_errors: dict
    rmse: dict
    mae: dict
    success: bool
    predictions: dict
    observations: dict
    estimation_error: float
    derived: dict = field(default_factory=dict)


def _as_series(values):
    array = np.asarray(values, dtype=float).ravel()
    if array.size < 2:
        raise ValueError("At least two observations are required for parameter estimation")
    if not np.all(np.isfinite(array)):
        raise ValueError("Observations contain non-finite values")
    return array


def _count(value):
    """Round a non-negative observation to an integer count."""
    return int(round(max(float(value), 0.0)))


class ParameterEstimator:
    """Fits SI, SIR and SEIR models to daily compartment data."""

    METHOD = "nonlinear least squares (trust-region reflective, multi-start)"

    def __init__(self, population):
        if population is None or population <= 0:
            raise ValueError("population must be a positive number")
        self.population = int(population)
        self.method = self.METHOD
        self.estimated_parameters = {}
        self.estimation_error = float("nan")
        self.results = {}

    def _fit(self, model_name, names, lower, upper, starts, simulate,
             observations, primary, derived_fn):
        """Generic multi-start least-squares fit with normalised residuals."""
        obs = {key: _as_series(value) for key, value in observations.items()}
        obs_names = list(obs)
        scales = {key: max(float(np.max(np.abs(value))), 1.0) for key, value in obs.items()}
        n_res = sum(value.size for value in obs.values())

        def residuals(params):
            try:
                prediction = simulate(params)
                res = np.concatenate([(prediction[k] - obs[k]) / scales[k] for k in obs_names])
            except (ValueError, RuntimeError, ArithmeticError):
                return np.full(n_res, 1.0e3)
            if not np.all(np.isfinite(res)):
                return np.full(n_res, 1.0e3)
            return res

        best = None
        for x0 in starts:
            try:
                fit = least_squares(residuals, np.asarray(x0, dtype=float),
                                    bounds=(np.asarray(lower, float), np.asarray(upper, float)),
                                    method="trf", x_scale="jac")
            except (ValueError, RuntimeError) as exc:
                logger.warning("%s fit from start %s failed: %s", model_name, x0, exc)
                continue
            if best is None or fit.cost < best.cost:
                best = fit
        if best is None:
            raise RuntimeError(f"{model_name}: every starting point failed to converge")

        params = best.x
        prediction = simulate(params)
        dof = max(n_res - params.size, 1)
        s2 = 2.0 * best.cost / dof
        try:
            cov = np.linalg.pinv(best.jac.T @ best.jac) * s2
            errors = np.sqrt(np.abs(np.diag(cov)))
        except (np.linalg.LinAlgError, ValueError):
            errors = np.full(params.size, np.nan)

        rmse = {k: float(np.sqrt(np.mean((prediction[k] - obs[k]) ** 2))) for k in obs_names}
        mae = {k: float(np.mean(np.abs(prediction[k] - obs[k]))) for k in obs_names}
        parameters = {name: float(value) for name, value in zip(names, params)}
        standard_errors = {name: float(value) for name, value in zip(names, errors)}
        result = FitResult(
            model_name=model_name,
            parameters=parameters,
            standard_errors=standard_errors,
            rmse=rmse,
            mae=mae,
            success=bool(best.success),
            predictions={k: np.asarray(v, dtype=float) for k, v in prediction.items()},
            observations=obs,
            estimation_error=rmse[primary],
            derived=derived_fn(parameters),
        )
        self.results[model_name] = result
        self.estimated_parameters[model_name] = parameters
        self.estimation_error = rmse[primary]
        return result

    def fit_si(self, infected):
        """Fit beta of the SI model (contact rate fixed at r = 10) to active cases."""
        infected = _as_series(infected)
        N = self.population
        n_days = infected.size - 1
        I0 = max(1, _count(infected[0]))
        contact_rate = 10.0

        def simulate(p):
            model = SIModel({"N": N, "beta": float(p[0]), "r": contact_rate,
                             "S0": N - I0, "I0": I0, "days": n_days, "dt": 1.0})
            return {"I": model.run_simulation()["I"]}

        return self._fit(
            "SI", ["beta"], [1e-4], [5.0], [[0.005], [0.01], [0.05]], simulate,
            {"I": infected}, "I",
            lambda params: {"effective_rate_beta_r": params["beta"] * contact_rate})

    def fit_sir(self, infected, recovered):
        """Fit beta and gamma of the SIR model to active cases and cumulative removals."""
        infected = _as_series(infected)
        recovered = _as_series(recovered)
        N = self.population
        n_days = infected.size - 1
        I0 = max(1, _count(infected[0]))
        R0 = _count(recovered[0])

        def simulate(p):
            model = SIRModel({"N": N, "beta": float(p[0]), "gamma": float(p[1]),
                              "I0": I0, "R0": R0, "days": n_days, "dt": 1.0})
            out = model.run_simulation()
            return {"I": out["I"], "R": out["R"]}

        starts = [[b, g] for b in (0.1, 0.3, 0.8) for g in (0.05, 0.2)]
        return self._fit(
            "SIR", ["beta", "gamma"], [1e-4, 1e-4], [5.0, 2.0], starts, simulate,
            {"I": infected, "R": recovered}, "I",
            lambda params: {"R0": params["beta"] / params["gamma"]})

    def fit_seir(self, exposed, infected, recovered):
        """Fit beta, sigma and gamma of the SEIR model (contact rate fixed at r = 1)."""
        exposed = _as_series(exposed)
        infected = _as_series(infected)
        recovered = _as_series(recovered)
        N = self.population
        n_days = infected.size - 1
        E0 = _count(exposed[0])
        I0 = max(1, _count(infected[0]))
        R0 = _count(recovered[0])

        def simulate(p):
            model = SEIRModel({"N": N, "beta": float(p[0]), "sigma": float(p[1]),
                               "gamma": float(p[2]), "r": 1.0, "E0": E0, "I0": I0,
                               "R0": R0, "days": n_days, "dt": 1.0})
            out = model.run_simulation()
            return {"E": out["E"], "I": out["I"], "R": out["R"]}

        starts = [[b, s, g] for b in (0.1, 0.5) for s in (0.1, 0.5) for g in (0.05, 0.3)]
        return self._fit(
            "SEIR", ["beta", "sigma", "gamma"], [1e-4, 1e-3, 1e-3], [5.0, 2.0, 2.0],
            starts, simulate,
            {"E": exposed, "I": infected, "R": recovered}, "I",
            lambda params: {"R0_beta_over_gamma": params["beta"] / params["gamma"]})


def write_estimation_report(path, fits, population, n_points):
    """Write output/results/parameter_estimation.txt with fitted values, errors and fit metrics."""
    lines = [
        "Parameter estimation results (Hubei Province COVID-19 data)",
        "=" * 70,
        f"Population N = {population}",
        f"Observations: {n_points} daily records",
        f"Method: {ParameterEstimator.METHOD}",
        "",
    ]
    if not fits:
        lines.append("No model could be fitted.")
    for name, fit in fits.items():
        lines.append(f"Model: {name}")
        lines.append("-" * 40)
        for key, value in fit.parameters.items():
            error = fit.standard_errors.get(key, float("nan"))
            lines.append(f"  {key:<8} = {value:.6g} +/- {error:.3g}")
        for key, value in fit.derived.items():
            lines.append(f"  {key} = {value:.6g}")
        for variable in fit.rmse:
            observed = fit.observations[variable]
            mean_abs = float(np.mean(np.abs(observed))) or 1.0
            relative = fit.rmse[variable] / mean_abs
            lines.append(f"  {variable}: RMSE = {fit.rmse[variable]:.6g}, "
                         f"MAE = {fit.mae[variable]:.6g}, relative RMSE = {relative:.2%}")
        lines.append(f"  Estimation error (RMSE of I) = {fit.estimation_error:.6g}")
        lines.append(f"  Optimiser converged: {fit.success}")
        lines.append("")
    write_text_lines(path, lines)
    return path
