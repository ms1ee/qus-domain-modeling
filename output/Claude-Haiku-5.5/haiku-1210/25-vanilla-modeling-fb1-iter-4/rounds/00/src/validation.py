"""Shared parameter, initial-condition and time-parameter validation helpers.

Every check returns a ValidationResult instead of raising, so a caller can collect
all anomalies in one pass. ``ensure_valid`` raises ``ValueError`` with every
collected message when at least one check failed.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, List, Mapping

ANOMALY_NEGATIVE = "negative_value"
ANOMALY_OUT_OF_RANGE = "out_of_range"
ANOMALY_INITIAL = "abnormal_initial_condition"
ANOMALY_TIME = "incorrect_time_parameter"
ANOMALY_POPULATION = "abnormal_population"
ANOMALY_NON_FINITE = "non_finite_value"


@dataclass
class ValidationResult:
    """Outcome of one validation check."""

    isValid: bool
    errorMessage: str = ""
    anomalyType: str = ""


def _valid() -> ValidationResult:
    return ValidationResult(True, "", "")


def _invalid(message: str, anomaly: str) -> ValidationResult:
    return ValidationResult(False, message, anomaly)


def check_finite(name: str, value) -> ValidationResult:
    """Check that ``value`` is a real, finite number."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return _invalid(f"{name} must be a real number, got {value!r}", ANOMALY_NON_FINITE)
    if not math.isfinite(number):
        return _invalid(f"{name} must be a finite number, got {value}", ANOMALY_NON_FINITE)
    return _valid()


def check_non_negative(name: str, value) -> ValidationResult:
    """Check that ``value`` is finite and >= 0."""
    result = check_finite(name, value)
    if not result.isValid:
        return result
    if float(value) < 0:
        return _invalid(f"{name} must not be negative, got {value}", ANOMALY_NEGATIVE)
    return _valid()


def check_positive(name: str, value) -> ValidationResult:
    """Check that ``value`` is finite and strictly > 0."""
    result = check_finite(name, value)
    if not result.isValid:
        return result
    number = float(value)
    if number < 0:
        return _invalid(f"{name} must be positive, got {value} (negative value)", ANOMALY_NEGATIVE)
    if number == 0:
        return _invalid(f"{name} must be strictly positive, got 0", ANOMALY_OUT_OF_RANGE)
    return _valid()


def check_range(name: str, value, low: float, high: float) -> ValidationResult:
    """Check that ``low <= value <= high``."""
    result = check_finite(name, value)
    if not result.isValid:
        return result
    number = float(value)
    if number < 0 and low >= 0:
        return _invalid(f"{name} must not be negative, got {value}", ANOMALY_NEGATIVE)
    if number < low or number > high:
        return _invalid(f"{name} must lie in [{low}, {high}], got {value}", ANOMALY_OUT_OF_RANGE)
    return _valid()


def check_positive_integer(name: str, value, anomaly: str = ANOMALY_OUT_OF_RANGE) -> ValidationResult:
    """Check that ``value`` is an integer-valued number > 0."""
    result = check_finite(name, value)
    if not result.isValid:
        return result
    number = float(value)
    if number < 0:
        return _invalid(f"{name} must not be negative, got {value}", ANOMALY_NEGATIVE)
    if number != math.floor(number):
        return _invalid(f"{name} must be an integer, got {value}", anomaly)
    if number == 0:
        return _invalid(f"{name} must be a positive integer, got 0", anomaly)
    return _valid()


def check_population(population) -> ValidationResult:
    """Check that the total population N is a positive integer."""
    return check_positive_integer("population size N", population, ANOMALY_POPULATION)


def check_initial_conditions(population, values: Mapping[str, object]) -> ValidationResult:
    """Check that initial compartment counts are non-negative and sum to N."""
    for name, value in values.items():
        result = check_non_negative(name, value)
        if not result.isValid:
            return _invalid(f"initial condition {result.errorMessage}", ANOMALY_INITIAL)
    total = sum(float(v) for v in values.values())
    pop = float(population)
    if abs(total - pop) > 1e-6 * max(1.0, pop):
        parts = ", ".join(f"{k}={v}" for k, v in values.items())
        return _invalid(
            f"initial conditions ({parts}) sum to {total:g}, but population N = {population}",
            ANOMALY_INITIAL,
        )
    return _valid()


def check_time_parameters(days, dt) -> ValidationResult:
    """Check simulation length (positive integer days) and step 0 < dt <= 1."""
    result = check_positive_integer("simulation days", days, ANOMALY_TIME)
    if not result.isValid:
        return result
    result = check_finite("time step dt", dt)
    if not result.isValid:
        return result
    if not 0.0 < float(dt) <= 1.0:
        return _invalid(f"time step dt must satisfy 0 < dt <= 1 day, got {dt}", ANOMALY_TIME)
    return _valid()


def collect_failures(results: Iterable[ValidationResult]) -> List[ValidationResult]:
    """Return only the failed results."""
    return [r for r in results if not r.isValid]


def ensure_valid(results: Iterable[ValidationResult]) -> None:
    """Raise ValueError listing every failed check (anomaly type + message)."""
    failures = collect_failures(results)
    if failures:
        message = "; ".join(f"[{f.anomalyType}] {f.errorMessage}" for f in failures)
        raise ValueError(message)
