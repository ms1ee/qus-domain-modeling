"""Parameter estimation for the SI, SIR and SEIR models fitted to processed data.

Two algorithms are supported: "least_squares" (trust-region reflective) and
"nelder-mead" (simplex). Both are run, and the solution with the smallest
residual cost is kept. Predictions are produced with the model classes
themselves, so the fitted parameters are consistent with the simulations.
"""

import logging
from dataclasses import dataclass

import numpy as np
from scipy.optimize import least_squares, minimize

from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from report import write_text_lines

logger = logging.getLogger(__name__)

PENALTY = 1.0e3
SUPPORTED_ALGORITHMS = ("least_squares", "nelder-mead")

MODEL_SPECS = {
    "SI": {"params": ["beta"], "lower": [1e-6], "upper": [1.0], "start": [0.01],
           "observed": ["I"], "required_fixed": ["r"]},
    "SIR": {"params": ["beta", "gamma"], "lower": [1e-6, 1e-4], "upper": [1.0, 1.0],
            "start": [0.1, 0.05], "observed": ["I", "R"], "required_fixed": []},
    "SEIR": {"params": ["beta", "sigma", "gamma"], "lower": [1e-6, 1e-3, 1e-3],
             "upper": [1.0, 1.0, 1.0], "start": [0.03, 0.1, 0.1],
             "observed": ["I", "R"], "required_fixed": ["r"]},
}


@dataclass
class EstimationResult:
    """Outcome of fitting one model to the observed data."""

    model_name: str
    algorithm: str
    fitted_parameters: dict
    standard_errors: dict
    estimation_error: float
    cost: float
    output_file_path: str = ""


def simulate_model(model_name, theta, population, init, days, fixed=None):
    """Simulate a model with parameter vector theta.

    Args:
        model_name: "SI", "SIR" or "SEIR".
        theta: parameter values in the order of MODEL_SPECS[model_name]["params"].
        population: total population N.
        init: dict with initial "I", "R" and optionally "E" values.
        days: number of simulated days.
        fixed: dict with fixed parameters (contact rate "r" for SI and SEIR).

    Returns:
        dict of arrays keyed by compartment names (one value per day).
    """
    fixed = fixed or {}
    total = float(population)
    i0 = float(init["I"])
    r0 = float(init.get("R", 0.0))
    e0 = float(init.get("E", 0.0))
    if model_name == "SI":
        config = {"N": total, "beta": float(theta[0]), "r": float(fixed.get("r", 10.0)),
                  "S0": total - i0, "I0": i0, "days": days, "dt": 1.0}
        out = SIModel(config).run_simulation()
        return {"S": out["S"], "I": out["I"], "R": np.zeros_like(out["I"])}
    if model_name == "SIR":
        config = {"N": total, "beta": float(theta[0]), "gamma": float(theta[1]),
                  "S0": total - i0 - r0, "I0": i0, "R0": r0, "days": days, "dt": 1.0}
        return SIRModel(config).run_simulation()
    if model_name == "SEIR":
        config = {"N": total, "beta": float(theta[0]), "sigma": float(theta[1]),
                  "gamma": float(theta[2]), "r": float(fixed.get("r", 20.0)),
                  "S0": total - e0 - i0 - r0, "E0": e0, "I0": i0, "R0": r0,
                  "days": days, "dt": 1.0}
        out = SEIRModel(config).run_simulation()
        return {"S": out["S"], "E": out["E"], "I": out["I"], "R": out["R"]}
    raise ValueError(f"unknown model '{model_name}'")


def _standard_errors(residual_fn, theta):
    """Approximate standard errors from a finite-difference Jacobian."""
    residuals = residual_fn(theta)
    jacobian = np.empty((residuals.size, theta.size))
    for j in range(theta.size):
        h = 1e-6 * max(abs(theta[j]), 1e-4)
        step = np.zeros_like(theta)
        step[j] = h
        jacobian[:, j] = (residual_fn(theta + step) - residual_fn(theta - step)) / (2.0 * h)
    dof = max(residuals.size - theta.size, 1)
    variance = float(np.sum(residuals ** 2)) / dof
    covariance = np.linalg.pinv(jacobian.T @ jacobian) * variance
    return np.sqrt(np.abs(np.diag(covariance)))


class ParameterEstimator:
    """Fits SI, SIR and SEIR parameters to observed daily series."""

    def __init__(self, algorithms=SUPPORTED_ALGORITHMS, max_iterations=500, tolerance=1e-8):
        algos = tuple(algorithms)
        if not algos:
            raise ValueError("at least one estimation algorithm is required")
        for algorithm in algos:
            if algorithm not in SUPPORTED_ALGORITHMS:
                raise ValueError(f"unsupported algorithm '{algorithm}'")
        if int(max_iterations) <= 0:
            raise ValueError("max_iterations must be positive")
        if float(tolerance) <= 0:
            raise ValueError("tolerance must be positive")
        self.algorithms = algos
        self.max_iterations = int(max_iterations)
        self.tolerance = float(tolerance)

    def _fit(self, algorithm, residuals, start, lower, upper):
        """Run one optimiser and return (theta, cost)."""
        if algorithm == "least_squares":
            result = least_squares(residuals, start, bounds=(lower, upper),
                                   max_nfev=self.max_iterations, xtol=self.tolerance,
                                   ftol=self.tolerance, gtol=self.tolerance)
            return result.x, float(np.sum(result.fun ** 2))

        def objective(theta):
            return float(np.sum(residuals(np.clip(theta, lower, upper)) ** 2))

        result = minimize(objective, start, method="Nelder-Mead",
                          options={"maxiter": self.max_iterations,
                                   "xatol": self.tolerance, "fatol": self.tolerance})
        return np.clip(result.x, lower, upper), float(result.fun)

    def estimate(self, model_name, observed, population, fixed=None):
        """Fit one model.

        Args:
            model_name: "SI", "SIR" or "SEIR".
            observed: dict of equal-length arrays with keys "I", "R" and
                optionally "E" (day 0 values are the initial conditions).
            population: total population N.
            fixed: dict of fixed parameters, e.g. {"r": 20}.

        Returns:
            EstimationResult with fitted parameters, standard errors and errors.
        """
        if model_name not in MODEL_SPECS:
            raise ValueError(f"unknown model '{model_name}'")
        spec = MODEL_SPECS[model_name]
        fixed = dict(fixed or {})
        for key in spec["required_fixed"]:
            if key not in fixed:
                raise ValueError(f"{model_name} estimation requires the fixed parameter '{key}'")
        data = {k: np.asarray(v, dtype=float) for k, v in observed.items()}
        for key in spec["observed"] + ["I"]:
            if key not in data:
                raise ValueError(f"observed series '{key}' is required for {model_name}")
        n = len(data["I"])
        if n < 3:
            raise ValueError("at least three observations are required for estimation")
        days = n - 1
        init = {"I": float(data["I"][0]),
                "R": float(data["R"][0]) if "R" in data else 0.0,
                "E": float(data["E"][0]) if "E" in data else 0.0}
        scales = {k: max(float(np.max(np.abs(data[k]))), 1.0) for k in spec["observed"]}
        lower = np.asarray(spec["lower"], dtype=float)
        upper = np.asarray(spec["upper"], dtype=float)
        n_out = len(spec["observed"]) * n

        def residuals(theta):
            """Scaled residuals between simulated and observed series."""
            theta = np.clip(np.asarray(theta, dtype=float), lower, upper)
            try:
                sim = simulate_model(model_name, theta, population, init, days, fixed)
            except (ValueError, FloatingPointError, OverflowError):
                return np.full(n_out, PENALTY)
            parts = [(sim[k] - data[k]) / scales[k] for k in spec["observed"]]
            return np.nan_to_num(np.concatenate(parts), nan=PENALTY,
                                 posinf=PENALTY, neginf=-PENALTY)

        best = None
        for algorithm in self.algorithms:
            try:
                theta, cost = self._fit(algorithm, residuals,
                                        np.asarray(spec["start"], dtype=float), lower, upper)
            except Exception as exc:  # optimiser failures should not stop the program
                logger.warning("%s fit with %s failed: %s", model_name, algorithm, exc)
                continue
            logger.info("%s fit with %s: cost=%.6g", model_name, algorithm, cost)
            if best is None or cost < best[2]:
                best = (algorithm, theta, cost)
        if best is None:
            raise RuntimeError(f"all estimation algorithms failed for {model_name}")

        algorithm, theta, cost = best
        theta = np.clip(theta, lower, upper)
        sim = simulate_model(model_name, theta, population, init, days, fixed)
        squared = [np.mean((sim[k] - data[k]) ** 2) for k in spec["observed"]]
        estimation_error = float(np.sqrt(np.sum(squared) / len(squared)))
        errors = _standard_errors(residuals, theta)
        fitted = {name: float(value) for name, value in zip(spec["params"], theta)}
        if model_name == "SIR":
            fitted["R0"] = fitted["beta"] / fitted["gamma"]
        elif model_name == "SEIR":
            fitted["R0"] = fitted["beta"] * float(fixed["r"]) / fitted["gamma"]
        standard_errors = {name: float(se) for name, se in zip(spec["params"], errors)}
        return EstimationResult(model_name=model_name, algorithm=algorithm,
                                fitted_parameters=fitted,
                                standard_errors=standard_errors,
                                estimation_error=estimation_error, cost=float(cost))


def write_estimation_report(path, results, population, train_days, algorithms):
    """Write output/results/parameter_estimation.txt and return its path."""
    lines = [
        "PARAMETER ESTIMATION RESULTS",
        f"Population N = {population:,.0f}",
        f"Training window = {train_days} days",
        f"Algorithms tried: {', '.join(algorithms)}",
        "Error metric: RMSE of fitted I and R in persons (estimation_error)",
        "",
    ]
    for name, result in results.items():
        lines.append(f"Model: {name} (best algorithm: {result.algorithm})")
        for param, value in result.fitted_parameters.items():
            se = result.standard_errors.get(param)
            if se is None:
                lines.append(f"  {param} = {value:.6g} (derived)")
            else:
                half = 1.96 * se
                lines.append(f"  {param} = {value:.6g} +/- {se:.3g} (SE), "
                             f"95% CI [{value - half:.6g}, {value + half:.6g}]")
        lines.append(f"  estimation_error (RMSE, persons) = {result.estimation_error:.6g}")
        lines.append(f"  cost (sum of squared scaled residuals) = {result.cost:.6g}")
        lines.append("")
    output = write_text_lines(path, lines)
    for result in results.values():
        result.output_file_path = output
    return output
