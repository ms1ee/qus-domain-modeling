"""Parameter estimation for the SI, SIR and SEIR models against observed data.

Each estimator fits by multi-start bounded least squares
(scipy.optimize.least_squares, trust-region reflective). Standard errors are
derived from the Jacobian at the optimum.
"""

import logging
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares

from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from settings import check_positive

logger = logging.getLogger(__name__)

PARAMETER_LOWER = 1e-6
PARAMETER_UPPER = 5.0
ESTIMATION_METHOD = "least_squares (trust-region reflective), multi-start"


@dataclass
class ParameterEstimate:
    """One fitted parameter with its standard error."""

    parameter_name: str
    fitted_value: float
    error: float
    estimation_method: str


@dataclass
class EstimationResult:
    """Outcome of fitting one model to the observed data."""

    model_name: str
    population: float
    days: int
    parameters: dict
    initial: dict
    estimates: list = field(default_factory=list)
    predictions: dict = field(default_factory=dict)
    rmse: dict = field(default_factory=dict)
    cost: float = float("nan")
    basic_reproduction_number: float = None
    method: str = ESTIMATION_METHOD


def _observed_arrays(observed, keys):
    """Extract and validate the observed series named in ``keys``."""
    arrays = {}
    for key in keys:
        if key not in observed:
            raise KeyError(f"observed data lacks series '{key}'")
        values = np.asarray(observed[key], dtype=float)
        if values.ndim != 1 or values.size < 3:
            raise ValueError(f"observed series '{key}' needs at least 3 points")
        if not np.all(np.isfinite(values)):
            raise ValueError(f"observed series '{key}' contains non-finite values")
        arrays[key] = values
    if len({arr.size for arr in arrays.values()}) != 1:
        raise ValueError("observed series must have equal length")
    return arrays


def _residual_scale(arrays):
    """Scale used to normalise residuals so that all series weigh comparably."""
    return max(max(float(np.max(np.abs(arr))) for arr in arrays.values()), 1.0)


def _multi_start_fit(residual, starts, lower_bounds, upper_bounds):
    """Run bounded least squares from several starts and keep the best cost."""
    best = None
    for x0 in starts:
        x0 = np.clip(np.asarray(x0, dtype=float), lower_bounds, upper_bounds)
        try:
            fit = least_squares(
                residual,
                x0,
                bounds=(lower_bounds, upper_bounds),
                method="trf",
                max_nfev=500,
            )
        except (ValueError, RuntimeError, FloatingPointError, ArithmeticError) as exc:
            logger.warning("least-squares start %s failed: %s", x0, exc)
            continue
        if not np.all(np.isfinite(fit.fun)):
            continue
        if best is None or fit.cost < best.cost:
            best = fit
    if best is None:
        raise RuntimeError("parameter estimation failed for every starting point")
    return best


def _standard_errors(fit):
    """Approximate parameter standard errors from the Jacobian at the optimum."""
    n_params = fit.x.size
    dof = max(fit.fun.size - n_params, 1)
    residual_variance = 2.0 * fit.cost / dof
    try:
        covariance = np.linalg.pinv(fit.jac.T @ fit.jac) * residual_variance
        return np.sqrt(np.clip(np.diag(covariance), 0.0, None))
    except np.linalg.LinAlgError:
        return np.full(n_params, np.nan)


def _rmse(predicted, observed):
    """Root mean squared error between two equal-length arrays."""
    predicted = np.asarray(predicted, dtype=float)
    observed = np.asarray(observed, dtype=float)
    return float(np.sqrt(np.mean((predicted - observed) ** 2)))


def estimate_si(observed, population):
    """Estimate the effective SI rate r*beta (with r fixed to 1) from infectious counts."""
    series = _observed_arrays(observed, ("I",))
    population = check_positive("population", population)
    days = series["I"].size - 1
    i0 = max(float(series["I"][0]), 1.0)
    initial = {"S0": population - i0, "I0": i0}
    scale = _residual_scale(series)

    def simulate(params):
        model = SIModel(
            {"N": population, "beta": float(params[0]), "r": 1.0, **initial,
             "days": days, "dt": 1.0}
        )
        return model.run_simulation()

    def residual(params):
        return (simulate(params)["I"] - series["I"]) / scale

    starts = [[0.05], [0.2], [0.5]]
    fit = _multi_start_fit(residual, starts, PARAMETER_LOWER, PARAMETER_UPPER)
    error = _standard_errors(fit)
    prediction = simulate(fit.x)
    parameters = {"beta": float(fit.x[0])}
    return EstimationResult(
        model_name="SI",
        population=population,
        days=days,
        parameters=parameters,
        initial=initial,
        estimates=[
            ParameterEstimate("beta_effective(r*beta)", float(fit.x[0]), float(error[0]), ESTIMATION_METHOD)
        ],
        predictions=prediction,
        rmse={"I": _rmse(prediction["I"], series["I"])},
        cost=float(fit.cost),
        basic_reproduction_number=None,
    )


def estimate_sir(observed, population):
    """Estimate beta and gamma of the SIR model from infectious and recovered counts."""
    series = _observed_arrays(observed, ("I", "R"))
    population = check_positive("population", population)
    days = series["I"].size - 1
    i0 = max(float(series["I"][0]), 1.0)
    r0 = max(float(series["R"][0]), 0.0)
    initial = {"S0": population - i0 - r0, "I0": i0, "R0": r0}
    scale = _residual_scale(series)

    def simulate(params):
        beta, gamma = float(params[0]), float(params[1])
        model = SIRModel(
            {"N": population, "beta": beta, "gamma": gamma, **initial,
             "days": days, "dt": 1.0}
        )
        return model.run_simulation()

    def residual(params):
        pred = simulate(params)
        return np.concatenate(
            [(pred["I"] - series["I"]) / scale, (pred["R"] - series["R"]) / scale]
        )

    starts = [[b, g] for b in (0.05, 0.2, 0.5) for g in (0.05, 0.2)]
    fit = _multi_start_fit(
        residual, starts,
        np.array([PARAMETER_LOWER, PARAMETER_LOWER]),
        np.array([PARAMETER_UPPER, PARAMETER_UPPER]),
    )
    error = _standard_errors(fit)
    prediction = simulate(fit.x)
    beta, gamma = float(fit.x[0]), float(fit.x[1])
    return EstimationResult(
        model_name="SIR",
        population=population,
        days=days,
        parameters={"beta": beta, "gamma": gamma},
        initial=initial,
        estimates=[
            ParameterEstimate("beta", beta, float(error[0]), ESTIMATION_METHOD),
            ParameterEstimate("gamma", gamma, float(error[1]), ESTIMATION_METHOD),
        ],
        predictions=prediction,
        rmse={"I": _rmse(prediction["I"], series["I"]), "R": _rmse(prediction["R"], series["R"])},
        cost=float(fit.cost),
        basic_reproduction_number=beta / gamma,
    )


def estimate_seir(observed, population):
    """Estimate beta, sigma and gamma of the SEIR model."""
    series = _observed_arrays(observed, ("E", "I", "R"))
    population = check_positive("population", population)
    days = series["I"].size - 1
    e0 = max(float(series["E"][0]), 0.0)
    i0 = max(float(series["I"][0]), 1.0)
    r0 = max(float(series["R"][0]), 0.0)
    initial = {"S0": population - e0 - i0 - r0, "E0": e0, "I0": i0, "R0": r0}
    scale = _residual_scale(series)

    def simulate(params):
        beta, sigma, gamma = (float(v) for v in params)
        model = SEIRModel(
            {"N": population, "beta": beta, "sigma": sigma, "gamma": gamma,
             **initial, "days": days, "dt": 1.0}
        )
        return model.run_simulation()

    def residual(params):
        pred = simulate(params)
        return np.concatenate(
            [
                (pred["E"] - series["E"]) / scale,
                (pred["I"] - series["I"]) / scale,
                (pred["R"] - series["R"]) / scale,
            ]
        )

    starts = [[b, s, g] for b in (0.05, 0.3) for s in (0.1, 0.3) for g in (0.05, 0.2)]
    fit = _multi_start_fit(
        residual, starts,
        np.array([PARAMETER_LOWER] * 3),
        np.array([PARAMETER_UPPER] * 3),
    )
    error = _standard_errors(fit)
    prediction = simulate(fit.x)
    beta, sigma, gamma = (float(v) for v in fit.x)
    return EstimationResult(
        model_name="SEIR",
        population=population,
        days=days,
        parameters={"beta": beta, "sigma": sigma, "gamma": gamma},
        initial=initial,
        estimates=[
            ParameterEstimate("beta", beta, float(error[0]), ESTIMATION_METHOD),
            ParameterEstimate("sigma", sigma, float(error[1]), ESTIMATION_METHOD),
            ParameterEstimate("gamma", gamma, float(error[2]), ESTIMATION_METHOD),
        ],
        predictions=prediction,
        rmse={
            "E": _rmse(prediction["E"], series["E"]),
            "I": _rmse(prediction["I"], series["I"]),
            "R": _rmse(prediction["R"], series["R"]),
        },
        cost=float(fit.cost),
        basic_reproduction_number=beta / gamma,
    )


def write_parameter_estimates(path, results, population, issues=None):
    """Write the fitted parameters, standard errors and fit statistics to a text file."""
    lines = [
        "Parameter estimation results",
        "Data source: data/epidemic_data.xlsx (Hubei Province COVID-19)",
        f"Population N = {population:,.0f}",
        "",
    ]
    for result in results:
        lines.append(f"Model: {result.model_name}")
        lines.append(f"Method: {result.method}")
        lines.append(f"Observation days: {result.days + 1}")
        lines.append("parameter\tfitted_value\tstandard_error\testimation_method")
        for estimate in result.estimates:
            lines.append(
                f"{estimate.parameter_name}\t{estimate.fitted_value:.6g}\t"
                f"{estimate.error:.6g}\t{estimate.estimation_method}"
            )
        for variable, value in result.rmse.items():
            lines.append(f"RMSE ({variable}) = {value:.4f}")
        if result.basic_reproduction_number is not None:
            lines.append(
                f"Basic reproduction number R0 = beta/gamma = {result.basic_reproduction_number:.4f}"
            )
        lines.append("")
    if issues:
        lines.append("Data validation messages:")
        lines.extend(f"- {issue}" for issue in issues)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    except OSError as exc:
        raise OSError(f"cannot write {path}: {exc}") from exc
    return path
