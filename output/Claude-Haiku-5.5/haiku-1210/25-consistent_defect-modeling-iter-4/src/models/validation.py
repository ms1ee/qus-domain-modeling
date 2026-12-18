"""Parameter validation shared by all infectious disease models.

The validator detects the following anomaly categories:

* ``missing_parameter``            - a required key is absent or None
* ``type_error``                   - a value is not a real number / integer
* ``non_finite``                   - NaN or infinite values
* ``negative_value``               - a rate, count or threshold is negative
* ``out_of_range``                 - a rate or size exceeds its plausible range
* ``abnormal_population``          - N is not a positive integer or is implausible
* ``abnormal_initial_condition``   - compartments are negative or do not sum to N
* ``incorrect_time_parameter``     - days / dt are non-positive or inconsistent
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from numbers import Real

import numpy as np

MAX_POPULATION = 10 ** 10
MAX_DAYS = 100000
MAX_INDIVIDUALS = 10 ** 6
DEFAULT_RATE_RANGE = (0.0, 1000.0)

RATE_RANGES = {
    "beta": (0.0, 100.0),
    "gamma": (0.0, 100.0),
    "sigma": (0.0, 100.0),
    "r": (0.0, 10000.0),
    "q": (0.0, 1.0),
    "deltaI": (0.0, 100.0),
    "gammaI": (0.0, 100.0),
    "lambda_val": (0.0, 100.0),
    "deltaH": (0.0, 100.0),
    "alpha": (0.0, 100.0),
    "sigma_rate": (0.0, 100.0),
    "v1": (0.0, 100.0),
    "v2": (0.0, 100.0),
}

MODEL_SPECS = {
    "si": {"rates": ("beta", "r"), "states": ("S0", "I0")},
    "sir": {"rates": ("beta", "gamma"), "states": ("S0", "I0", "R0")},
    "seir": {
        "rates": ("beta", "sigma", "gamma", "r"),
        "states": ("S0", "E0", "I0", "R0"),
    },
    "isolation_seir": {
        "rates": ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
                  "lambda_val", "deltaH", "alpha"),
        "states": ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0"),
    },
}

SPATIAL_RATES = ("sigma", "beta", "sigma_rate", "gamma", "v1", "v2")
SPATIAL_REQUIRED = (
    "grid_size", "num_individuals", "sigma", "beta", "sigma_rate", "gamma",
    "v1", "v2", "isolation_duration", "days", "dt", "initial_infected",
    "distance_threshold",
)


@dataclass
class ValidationError:
    """One detected parameter anomaly."""

    parameter_name: str
    error_type: str
    message: str

    def __str__(self) -> str:
        return f"[{self.error_type}] {self.message}"


def _is_real(value) -> bool:
    return isinstance(value, Real) and not isinstance(value, bool)


def _is_int_like(value) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, np.integer)):
        return True
    return (isinstance(value, (float, np.floating)) and math.isfinite(value)
            and float(value).is_integer())


class ParameterValidator:
    """Collects ``ValidationError`` objects for a model configuration."""

    validation_rules = [
        "missing_parameter", "type_error", "non_finite", "negative_value",
        "out_of_range", "abnormal_population", "abnormal_initial_condition",
        "incorrect_time_parameter",
    ]

    def __init__(self):
        self.errors: list[ValidationError] = []

    def _add(self, name: str, error_type: str, message: str) -> None:
        self.errors.append(ValidationError(name, error_type, message))

    def check_number(self, name: str, value) -> bool:
        """Check that a value is a finite real number."""
        if not _is_real(value):
            self._add(name, "type_error",
                      f"'{name}' must be a real number, got {value!r}")
            return False
        if not math.isfinite(float(value)):
            self._add(name, "non_finite", f"'{name}' must be finite, got {value}")
            return False
        return True

    def check_rate(self, name: str, value) -> None:
        """Check a rate parameter for sign and plausible magnitude."""
        if not self.check_number(name, value):
            return
        lo, hi = RATE_RANGES.get(name, DEFAULT_RATE_RANGE)
        if value < lo:
            self._add(name, "negative_value",
                      f"'{name}' must be non-negative, got {value}")
        elif value > hi:
            self._add(name, "out_of_range",
                      f"'{name}'={value} is outside the plausible range [{lo}, {hi}]")

    def check_population(self, population) -> bool:
        """Check that the total population is a plausible positive integer."""
        if not _is_int_like(population):
            self._add("N", "abnormal_population",
                      f"population N must be a positive integer, got {population!r}")
            return False
        if population < 0:
            self._add("N", "negative_value",
                      f"population N must be non-negative, got {population}")
            return False
        if population == 0 or population > MAX_POPULATION:
            self._add("N", "abnormal_population",
                      f"population N={population} must lie in [1, {MAX_POPULATION}]")
            return False
        return True

    def check_initial(self, states, config: dict, population_valid: bool) -> None:
        """Check initial compartment counts and their sum against N."""
        values = {}
        for name in states:
            value = config[name]
            if not _is_int_like(value):
                self._add(name, "abnormal_initial_condition",
                          f"initial count {name} must be an integer, got {value!r}")
                continue
            if value < 0:
                self._add(name, "abnormal_initial_condition",
                          f"initial count {name} must be non-negative, got {value}")
                continue
            values[name] = int(value)
        if population_valid and len(values) == len(states):
            total = sum(values.values())
            population = int(config["N"])
            if total != population:
                self._add("N", "abnormal_initial_condition",
                          f"initial compartments sum to {total} but N={population}")

    def check_time(self, days, dt) -> None:
        """Check the simulation length and the integration step."""
        if not _is_int_like(days) or days <= 0 or days > MAX_DAYS:
            self._add("days", "incorrect_time_parameter",
                      f"'days' must be a positive integer not exceeding {MAX_DAYS}, got {days!r}")
        if self.check_number("dt", dt):
            if dt <= 0 or dt > 1:
                self._add("dt", "incorrect_time_parameter",
                          f"'dt' must lie in (0, 1], got {dt}")
            elif abs(1.0 / dt - round(1.0 / dt)) > 1e-9:
                self._add("dt", "incorrect_time_parameter",
                          f"'dt'={dt} must divide one day evenly (1/dt must be an integer)")

    def validate(self, model: str, config: dict) -> list:
        """Validate a compartmental model configuration (si, sir, seir, isolation_seir)."""
        if model not in MODEL_SPECS:
            raise ValueError(f"Unknown model '{model}'")
        spec = MODEL_SPECS[model]
        self.errors = []
        required = ["N", "days", "dt"] + list(spec["rates"]) + list(spec["states"])
        missing = [key for key in required if config.get(key) is None]
        for key in missing:
            self._add(key, "missing_parameter",
                      f"Required parameter '{key}' is missing")
        if missing:
            return list(self.errors)
        population_ok = self.check_population(config["N"])
        for rate in spec["rates"]:
            self.check_rate(rate, config[rate])
        self.check_initial(spec["states"], config, population_ok)
        self.check_time(config["days"], config["dt"])
        return list(self.errors)

    def validate_spatial(self, config: dict) -> list:
        """Validate the spatial Brownian model configuration."""
        self.errors = []
        missing = [key for key in SPATIAL_REQUIRED if config.get(key) is None]
        for key in missing:
            self._add(key, "missing_parameter",
                      f"Required parameter '{key}' is missing")
        if missing:
            return list(self.errors)
        for rate in SPATIAL_RATES:
            self.check_rate(rate, config[rate])
        self.check_time(config["days"], config["dt"])

        grid = config["grid_size"]
        if not _is_int_like(grid) or grid < 1:
            self._add("grid_size", "out_of_range",
                      f"grid_size must be a positive integer, got {grid!r}")
        n_ind = config["num_individuals"]
        n_ok = _is_int_like(n_ind) and 1 <= n_ind <= MAX_INDIVIDUALS
        if not n_ok:
            self._add("num_individuals", "abnormal_population",
                      f"num_individuals must be an integer in [1, {MAX_INDIVIDUALS}], got {n_ind!r}")
        infected = config["initial_infected"]
        if not _is_int_like(infected) or infected < 0 or (n_ok and infected > n_ind):
            self._add("initial_infected", "abnormal_initial_condition",
                      f"initial_infected must be an integer in [0, num_individuals], got {infected!r}")
        if self.check_number("distance_threshold", config["distance_threshold"]):
            if config["distance_threshold"] <= 0:
                self._add("distance_threshold", "out_of_range",
                          "distance_threshold must be positive")
        if self.check_number("isolation_duration", config["isolation_duration"]):
            if config["isolation_duration"] < 0:
                self._add("isolation_duration", "negative_value",
                          "isolation_duration must be non-negative")
        return list(self.errors)


def raise_if_invalid(errors: list) -> None:
    """Raise ValueError whose message lists every detected anomaly."""
    if errors:
        raise ValueError("Invalid model parameters: "
                         + "; ".join(error.message for error in errors))
