"""Parameter validation, anomaly classification and result consistency checks."""

from __future__ import annotations

import math
from typing import Any, Iterable, Mapping, Sequence

import numpy as np

CATEGORY_NEGATIVE = "negative_values"
CATEGORY_OUT_OF_RANGE = "out_of_range"
CATEGORY_INITIAL = "abnormal_initial_conditions"
CATEGORY_TIME = "incorrect_time_parameters"
CATEGORY_POPULATION = "abnormal_population"
CATEGORY_NON_NUMERIC = "non_numeric_value"

POPULATION_KEYS = ("N", "num_individuals")
TIME_KEYS = ("days", "dt")
INITIAL_KEYS = ("S0", "E0", "I0", "R0", "Sq0", "Eq0", "H0")
DIVISOR_KEYS = ("gamma", "sigma")


def is_number(value: Any) -> bool:
    """Return True for real numeric values (booleans are not numbers here)."""
    return isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(value, bool)


def _is_whole(value: float) -> bool:
    """Return True when the float is finite and integer valued."""
    return math.isfinite(value) and float(value).is_integer()


class ParameterValidator:
    """Detects parameter anomalies and records one human-readable message per problem.

    Anomaly categories: negative values, out-of-range parameters (including zero
    divisors), abnormal initial conditions, incorrect time parameters, abnormal
    population values and non-numeric values.
    """

    def __init__(self) -> None:
        self.anomaly_types_detected = 0
        self.error_messages: list[str] = []
        self._categories: set[str] = set()

    def reset(self) -> None:
        """Clear all previously recorded problems."""
        self.anomaly_types_detected = 0
        self.error_messages = []
        self._categories = set()

    def add_error(self, category: str, message: str) -> None:
        """Record one anomaly."""
        self._categories.add(category)
        self.error_messages.append(message)
        self.anomaly_types_detected = len(self._categories)

    def validate(self, config: Mapping[str, Any],
                 divisor_keys: Sequence[str] = DIVISOR_KEYS) -> bool:
        """Run every check; return True when no anomaly was found."""
        self.reset()
        self._check_types(config)
        self._check_population(config)
        self._check_time(config)
        self._check_initial_conditions(config)
        self._check_divisors(config, divisor_keys)
        return not self.error_messages

    def raise_if_invalid(self) -> None:
        """Raise ValueError listing every recorded problem."""
        if self.error_messages:
            raise ValueError("Invalid model parameters: " + "; ".join(self.error_messages))

    def ensure_valid(self, config: Mapping[str, Any],
                     divisor_keys: Sequence[str] = DIVISOR_KEYS) -> None:
        """Validate and raise ValueError on any anomaly."""
        self.validate(config, divisor_keys)
        self.raise_if_invalid()

    def _check_types(self, config: Mapping[str, Any]) -> None:
        for key, value in config.items():
            if value is None or isinstance(value, (bool, str)):
                continue
            if not is_number(value):
                self.add_error(CATEGORY_NON_NUMERIC,
                               f"Parameter '{key}' must be numeric (got {value!r})")
            elif not math.isfinite(float(value)):
                self.add_error(CATEGORY_NON_NUMERIC,
                               f"Parameter '{key}' is not a finite number (got {value})")
            elif float(value) < 0 and key not in POPULATION_KEYS + TIME_KEYS + INITIAL_KEYS:
                self.add_error(CATEGORY_NEGATIVE,
                               f"Parameter '{key}' is negative (got {value}); it must be >= 0")

    def _check_population(self, config: Mapping[str, Any]) -> None:
        for key in POPULATION_KEYS:
            value = config.get(key)
            if not is_number(value):
                continue
            if not _is_whole(float(value)) or value <= 0:
                self.add_error(CATEGORY_POPULATION,
                               f"Population '{key}' must be a positive integer (got {value})")

    def _check_time(self, config: Mapping[str, Any]) -> None:
        days = config.get("days")
        if is_number(days) and (not _is_whole(float(days)) or days <= 0):
            self.add_error(CATEGORY_TIME,
                           f"Simulation days must be a positive integer (got {days})")
        dt = config.get("dt")
        if is_number(dt) and not 0 < float(dt) <= 1:
            self.add_error(CATEGORY_TIME,
                           f"Time step dt must satisfy 0 < dt <= 1 (got {dt})")

    def _check_initial_conditions(self, config: Mapping[str, Any]) -> None:
        present: dict[str, float] = {}
        for key in INITIAL_KEYS:
            value = config.get(key)
            if not is_number(value):
                continue
            present[key] = float(value)
            if value < 0:
                self.add_error(CATEGORY_INITIAL,
                               f"Initial condition '{key}' is negative (got {value})")
        population = config.get("N")
        if present and is_number(population):
            total = sum(present.values())
            if abs(total - float(population)) > 1e-6:
                self.add_error(CATEGORY_INITIAL,
                               f"Initial conditions sum to {total:g} but must equal N={float(population):g}")

    def _check_divisors(self, config: Mapping[str, Any], keys: Iterable[str]) -> None:
        for key in keys:
            value = config.get(key)
            if is_number(value) and float(value) == 0.0:
                self.add_error(CATEGORY_OUT_OF_RANGE,
                               f"Parameter '{key}' is 0, which causes division by zero "
                               f"(e.g. R0 = beta/gamma or 1/sigma); it must be > 0")


def check_result_consistency(result: Mapping[str, Any], population: float | None = None,
                             compartments: Sequence[str] = ("S", "E", "I", "R"),
                             tolerance: float = 1e-6) -> list[str]:
    """Check that compartments are finite, non-negative and sum to the population."""
    issues: list[str] = []
    present = [name for name in compartments if name in result]
    for name in present:
        values = np.asarray(result[name], dtype=float)
        if not np.all(np.isfinite(values)):
            issues.append(f"{name} contains non-finite values")
        elif values.min() < -tolerance:
            issues.append(f"{name} has negative values (min {values.min():.3g})")
    if population is not None and present and len(present) == len(compartments):
        total = sum(np.asarray(result[name], dtype=float) for name in present)
        deviation = float(np.max(np.abs(total - population)))
        if deviation > tolerance * max(float(population), 1.0):
            issues.append(f"population not conserved (max deviation {deviation:.3g})")
    return issues
