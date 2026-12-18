"""Model prediction errors, parameter sensitivity and latent-period study."""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from parameter_estimation import FitOutcome, ParameterEstimator, simulate_model

LOGGER = logging.getLogger(__name__)

MODEL_ORDER = ("SI", "SIR", "SEIR")


@dataclass
class PredictionErrorMetric:
    """MSE and MAE of a model's prediction of the infectious series."""

    model_name: str
    mse: float
    mae: float


def error_metrics(prediction: np.ndarray, observed: np.ndarray) -> Tuple[float, float]:
    """Return (MSE, MAE) between two equally long arrays."""
    prediction = np.asarray(prediction, dtype=float)
    observed = np.asarray(observed, dtype=float)
    if prediction.shape != observed.shape or prediction.size == 0:
        raise ValueError("prediction and observation must be non-empty and equal in shape")
    difference = prediction - observed
    return float(np.mean(difference ** 2)), float(np.mean(np.abs(difference)))


def _initial_from_observed(observed: Mapping[str, np.ndarray], index: int) -> Dict[str, float]:
    return {
        "I0": float(observed["I"][index]),
        "R0": float(observed["R"][index]) if "R" in observed else 0.0,
        "E0": float(observed["E"][index]) if "E" in observed else 0.0,
    }


class ModelEvaluator:
    """Computes in-sample and out-of-sample prediction errors for each model.

    In-sample: the model fitted to all data is simulated from day 0.
    Out-of-sample: the model is refitted on the first ``train_fraction`` of
    the data and forecast from the last training day onwards.
    """

    def __init__(self, estimator: ParameterEstimator, train_fraction: float = 0.6) -> None:
        if not 0.3 <= float(train_fraction) < 0.95:
            raise ValueError("train_fraction must lie in [0.3, 0.95)")
        self.estimator = estimator
        self.train_fraction = float(train_fraction)

    def evaluate(self, observed: Mapping[str, np.ndarray], population: float,
                 fits: Mapping[str, FitOutcome]) -> List[PredictionErrorMetric]:
        """Compute MSE and MAE on the infectious series for every fitted model."""
        infected = np.asarray(observed["I"], dtype=float)
        n = infected.size
        split = int(round(self.train_fraction * (n - 1)))
        if split < 2 or split > n - 3:
            raise ValueError("not enough data for an out-of-sample split")
        metrics: List[PredictionErrorMetric] = []
        for name in MODEL_ORDER:
            if name not in fits:
                continue
            try:
                full = simulate_model(name, fits[name].parameters, population,
                                      _initial_from_observed(observed, 0), n - 1,
                                      self.estimator.dt)
                mse, mae = error_metrics(full["I"], infected)
                metrics.append(PredictionErrorMetric(f"{name} (in-sample)", mse, mae))

                train = {key: np.asarray(values)[:split + 1]
                         for key, values in observed.items()}
                train_fit = self.estimator.fit(name, train, population)
                horizon = n - 1 - split
                forecast = simulate_model(name, train_fit.parameters, population,
                                          _initial_from_observed(observed, split),
                                          horizon, self.estimator.dt)
                mse_oos, mae_oos = error_metrics(forecast["I"][1:], infected[split + 1:])
                metrics.append(PredictionErrorMetric(f"{name} (out-of-sample)",
                                                     mse_oos, mae_oos))
            except (ValueError, RuntimeError) as exc:
                LOGGER.error("evaluation of %s failed: %s", name, exc)
        return metrics


SENSITIVITY_SPECS = {
    "SIR": {
        "config": {"N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999,
                   "I0": 1, "R0": 0, "days": 100, "dt": 1.0},
        "parameters": ("beta", "gamma"),
    },
    "SEIR": {
        # beta raised to 0.3 so that the epidemic takes off (R0 = 3).
        "config": {"N": 10000, "beta": 0.3, "sigma": 0.1, "gamma": 0.1,
                   "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0},
        "parameters": ("beta", "sigma", "gamma"),
    },
}


@dataclass
class SensitivityResult:
    """Model output for one perturbed parameter value."""

    model_name: str
    parameter_name: str
    parameter_value: float
    perturbation_percent: float
    peak_infected: float
    final_recovered: float


class SensitivityAnalyzer:
    """One-at-a-time sensitivity analysis of peak infection and final size."""

    def __init__(self, perturbations_percent: Sequence[float] = (-20.0, -10.0, 0.0, 10.0, 20.0),
                 elasticity_step_percent: float = 10.0) -> None:
        for value in perturbations_percent:
            if not -100.0 < float(value) < 100.0:
                raise ValueError("perturbations must lie in (-100, 100) percent")
        if float(elasticity_step_percent) <= 0:
            raise ValueError("elasticity_step_percent must be positive")
        self.perturbations = [float(v) for v in perturbations_percent]
        self.elasticity_step = float(elasticity_step_percent) / 100.0

    @staticmethod
    def _simulate(model_name: str, config: Mapping[str, float]) -> Tuple[float, float]:
        if model_name == "SIR":
            result = SIRModel(dict(config)).run_simulation()
        elif model_name == "SEIR":
            result = SEIRModel(dict(config)).run_simulation()
        else:
            raise ValueError(f"unknown model {model_name!r}")
        return float(np.max(result["I"])), float(result["R"][-1])

    def run(self) -> List[SensitivityResult]:
        """Simulate every perturbation of every parameter."""
        rows: List[SensitivityResult] = []
        for model_name, spec in SENSITIVITY_SPECS.items():
            for parameter in spec["parameters"]:
                base_value = float(spec["config"][parameter])
                for percent in self.perturbations:
                    config = dict(spec["config"])
                    config[parameter] = base_value * (1.0 + percent / 100.0)
                    peak, final = self._simulate(model_name, config)
                    rows.append(SensitivityResult(model_name, parameter,
                                                  config[parameter], percent,
                                                  peak, final))
        return rows

    def elasticities(self) -> List[Dict[str, float]]:
        """Central-difference elasticities of peak and final size.

        elasticity = (f(p + h) - f(p - h)) / (f(p) * 2h) with h the relative step.
        """
        table: List[Dict[str, float]] = []
        h = self.elasticity_step
        for model_name, spec in SENSITIVITY_SPECS.items():
            base_peak, base_final = self._simulate(model_name, spec["config"])
            for parameter in spec["parameters"]:
                base_value = float(spec["config"][parameter])
                up = dict(spec["config"])
                up[parameter] = base_value * (1.0 + h)
                down = dict(spec["config"])
                down[parameter] = base_value * (1.0 - h)
                peak_up, final_up = self._simulate(model_name, up)
                peak_down, final_down = self._simulate(model_name, down)
                elas_peak = ((peak_up - peak_down) / (base_peak * 2.0 * h)
                             if base_peak > 0 else math.nan)
                elas_final = ((final_up - final_down) / (base_final * 2.0 * h)
                              if base_final > 0 else math.nan)
                table.append({"model": model_name, "parameter": parameter,
                              "elasticity_peak": elas_peak,
                              "elasticity_final": elas_final})
        return table


LATENT_SCENARIOS = {
    "PRD parameters (beta=0.03)": {"beta": 0.03},
    "epidemic parameters (beta=0.3)": {"beta": 0.3},
}


@dataclass
class LatentPeriodComparison:
    """Peak and final size of the SEIR model with/without latent infectiousness."""

    scenario: str
    infectious_during_latent: bool
    peak_infected: float
    peak_day: int
    final_recovered: float
    output_file: str


def compare_latent_infectiousness(scenarios: Optional[Mapping[str, Mapping[str, float]]] = None,
                                  output_file: str = "results/latent_period_comparison.txt"
                                  ) -> List[LatentPeriodComparison]:
    """Compare SEIR runs with and without infectiousness in the latent period."""
    if scenarios is None:
        scenarios = LATENT_SCENARIOS
    comparisons: List[LatentPeriodComparison] = []
    for label, overrides in scenarios.items():
        for flag in (False, True):
            config = dict(SEIR_DEFAULTS)
            config.update(overrides)
            config["infectious_during_latent"] = flag
            result = SEIRModel(config).run_simulation()
            peak_day = int(np.argmax(result["I"]))
            comparisons.append(LatentPeriodComparison(
                scenario=label,
                infectious_during_latent=flag,
                peak_infected=float(result["I"][peak_day]),
                peak_day=peak_day,
                final_recovered=float(result["R"][-1]),
                output_file=output_file,
            ))
    return comparisons
