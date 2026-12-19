"""Parameter validation and result consistency checks for all epidemic models."""
from __future__ import annotations

import math
from dataclasses import dataclass
from numbers import Real
from typing import Dict, List

import numpy as np

ANOMALY_MISSING = "missing_parameter"
ANOMALY_NON_FINITE = "non_finite_value"
ANOMALY_NEGATIVE = "negative_value"
ANOMALY_OUT_OF_RANGE = "out_of_range"
ANOMALY_POPULATION = "abnormal_population"
ANOMALY_INITIAL = "abnormal_initial_condition"
ANOMALY_TIME = "incorrect_time_parameter"
ANOMALY_INCONSISTENT = "inconsistent_result"

MAX_POPULATION = 10 ** 9

MODEL_SPECS: Dict[str, Dict[str, List[str]]] = {
    "SI": {
        "required": ["N", "beta", "r", "S0", "I0", "days", "dt"],
        "rates": ["beta", "r"],
        "initial": ["S0", "I0"],
    },
    "SIR": {
        "required": ["N", "beta", "gamma", "S0", "I0", "R0", "days", "dt"],
        "rates": ["beta", "gamma"],
        "initial": ["S0", "I0", "R0"],
    },
    "SEIR": {
        "required": ["N", "beta", "sigma", "gamma", "r", "S0", "E0", "I0", "R0",
                     "days", "dt"],
        "rates": ["beta", "sigma", "gamma", "r"],
        "initial": ["S0", "E0", "I0", "R0"],
    },
    "ISOLATION": {
        "required": ["N", "beta", "sigma", "gamma", "q", "deltaI", "gammaI",
                     "lambda_val", "deltaH", "alpha", "S0", "E0", "I0", "Sq0",
                     "Eq0", "H0", "R0", "days", "dt"],
        "rates": ["beta", "sigma", "gamma", "q", "deltaI", "gammaI",
                  "lambda_val", "deltaH", "alpha"],
        "initial": ["S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0"],
    },
}

# Plausibility upper limits for per-day rates (values above are "out of range").
UPPER_LIMITS = {
    "beta": 10.0, "gamma": 10.0, "sigma": 10.0, "r": 1000.0, "q": 10.0,
    "deltaI": 10.0, "gammaI": 10.0, "lambda_val": 10.0, "deltaH": 10.0,
    "alpha": 10.0,
}


@dataclass
class ValidationError:
    """A single detected parameter anomaly."""

    anomalyType: str
    message: str


class ParameterValidator:
    """Checks model configurations and reports anomalies with specific messages.

    Detected anomaly types: missing_parameter, non_finite_value, negative_value,
    out_of_range, abnormal_population, abnormal_initial_condition and
    incorrect_time_parameter.
    """

    def __init__(self) -> None:
        self.errors: List[ValidationError] = []
        self.anomalyTypesDetected: int = 0

    def _add(self, anomaly: str, message: str) -> None:
        self.errors.append(ValidationError(anomaly, message))
        self.anomalyTypesDetected = len({e.anomalyType for e in self.errors})

    def validate(self, model_kind: str, config: dict) -> List[ValidationError]:
        """Validate a configuration dictionary for the given model kind."""
        self.errors = []
        self.anomalyTypesDetected = 0
        if model_kind not in MODEL_SPECS:
            raise ValueError(f"Unknown model kind: {model_kind}")
        if not isinstance(config, dict):
            self._add(ANOMALY_MISSING, "configuration must be a dictionary")
            return list(self.errors)
        spec = MODEL_SPECS[model_kind]
        values = self._check_presence_and_numbers(model_kind, config, spec)
        self._check_rates(values, spec)
        self._check_population(values)
        self._check_initial(values, spec)
        self._check_time(values)
        return list(self.errors)

    def _check_presence_and_numbers(self, kind, config, spec) -> Dict[str, float]:
        missing = [k for k in spec["required"] if k not in config]
        if missing:
            self._add(ANOMALY_MISSING,
                      f"{kind}: missing required parameter(s): {', '.join(missing)}")
        values: Dict[str, float] = {}
        for key in spec["required"]:
            if key not in config:
                continue
            raw = config[key]
            if isinstance(raw, bool) or not isinstance(raw, Real):
                self._add(ANOMALY_NON_FINITE,
                          f"{key} must be a real number, got {raw!r}")
                continue
            value = float(raw)
            if not math.isfinite(value):
                self._add(ANOMALY_NON_FINITE, f"{key} must be finite, got {value}")
                continue
            values[key] = value
        return values

    def _check_rates(self, values, spec) -> None:
        for key in spec["rates"]:
            if key not in values:
                continue
            value = values[key]
            if value < 0:
                self._add(ANOMALY_NEGATIVE,
                          f"{key} must be non-negative, got {value}")
            elif key in UPPER_LIMITS and value > UPPER_LIMITS[key]:
                self._add(ANOMALY_OUT_OF_RANGE,
                          f"{key}={value} exceeds the plausible upper limit "
                          f"{UPPER_LIMITS[key]}")

    def _check_population(self, values) -> None:
        if "N" not in values:
            return
        n_value = values["N"]
        if n_value <= 0 or not n_value.is_integer() or n_value > MAX_POPULATION:
            self._add(ANOMALY_POPULATION,
                      f"N must be a positive integer not larger than {MAX_POPULATION}, "
                      f"got {n_value}")

    def _check_initial(self, values, spec) -> None:
        initial_keys = spec["initial"]
        for key in initial_keys:
            if key in values and values[key] < 0:
                self._add(ANOMALY_INITIAL,
                          f"initial compartment {key} must be non-negative, "
                          f"got {values[key]}")
        n_ok = "N" in values and values["N"] > 0 and values["N"].is_integer()
        if n_ok and all(k in values for k in initial_keys):
            total = sum(values[k] for k in initial_keys)
            if abs(total - values["N"]) > 0.5:
                self._add(ANOMALY_INITIAL,
                          f"initial compartments sum to {total:g} but N={values['N']:g}")
            for key in initial_keys:
                if values[key] > values["N"]:
                    self._add(ANOMALY_INITIAL,
                              f"initial compartment {key}={values[key]:g} exceeds N")

    def _check_time(self, values) -> None:
        if "days" in values:
            days = values["days"]
            if days <= 0 or not days.is_integer():
                self._add(ANOMALY_TIME,
                          f"days must be a positive integer, got {days}")
        if "dt" in values:
            dt = values["dt"]
            if dt <= 0 or dt > 1.0:
                self._add(ANOMALY_TIME,
                          f"dt must lie in (0, 1] days, got {dt}")
            else:
                steps = 1.0 / dt
                if abs(steps - round(steps)) > 1e-6:
                    self._add(ANOMALY_TIME,
                              f"dt={dt} must divide one day evenly (1/dt integer)")


def validate_or_raise(model_kind: str, config: dict) -> ParameterValidator:
    """Validate a configuration and raise ValueError listing all anomalies."""
    validator = ParameterValidator()
    errors = validator.validate(model_kind, config)
    if errors:
        raise ValueError(f"Invalid {model_kind} parameters: "
                         + "; ".join(e.message for e in errors))
    return validator


def check_result_consistency(result: dict, population: float,
                             tolerance: float = 1e-4,
                             label: str = "result") -> List[ValidationError]:
    """Check that compartments are finite, non-negative and sum to the population."""
    errors: List[ValidationError] = []
    keys = [k for k in ("S", "E", "I", "R", "Sq", "Eq", "H") if k in result]
    if not keys:
        return [ValidationError(ANOMALY_INCONSISTENT, f"{label}: no compartments found")]
    arrays = {k: np.asarray(result[k], dtype=float) for k in keys}
    for key, array in arrays.items():
        if not np.all(np.isfinite(array)):
            errors.append(ValidationError(ANOMALY_INCONSISTENT,
                                          f"{label}: {key} contains non-finite values"))
        if array.size and np.min(array) < -tolerance * population:
            errors.append(ValidationError(ANOMALY_INCONSISTENT,
                                          f"{label}: {key} has negative values"))
    total = sum(arrays.values())
    max_dev = float(np.max(np.abs(total - population)))
    if max_dev > tolerance * population:
        errors.append(ValidationError(
            ANOMALY_INCONSISTENT,
            f"{label}: compartments deviate from N={population} by up to {max_dev:.4g}"))
    return errors
