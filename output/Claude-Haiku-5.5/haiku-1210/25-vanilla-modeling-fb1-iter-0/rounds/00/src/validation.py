"""Parameter and data validation helpers shared by the models and pipelines."""

from __future__ import annotations

import math
import numbers
from dataclasses import dataclass
from typing import Dict, List

# Upper plausibility bound for per-day rates and contact rates.
RATE_UPPER_BOUND = 100.0


@dataclass
class ValidationResult:
    """A single detected parameter anomaly."""

    anomalyType: str
    message: str
    isValid: bool


def _is_real(value) -> bool:
    """True for finite real numbers (bool excluded)."""
    return (
        isinstance(value, numbers.Real)
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _is_positive_integer(value) -> bool:
    """True for positive integers, including integral floats such as 160.0."""
    if isinstance(value, bool):
        return False
    if isinstance(value, numbers.Integral):
        return value > 0
    if isinstance(value, float) and value.is_integer():
        return value > 0
    return False


def check_model_parameters(
    N,
    rates: Dict[str, float],
    initial: Dict[str, float],
    days,
    dt,
    divisor_keys=(),
    rate_upper: float = RATE_UPPER_BOUND,
) -> List[ValidationResult]:
    """Check a compartment model's parameters and return all anomalies found.

    Detected anomaly types:
      - abnormal_population: N not finite or not positive
      - non_numeric_value: a parameter or initial count is not a finite number
      - negative_value: a rate or initial count is negative
      - out_of_range: a rate exceeds the plausible upper bound
      - division_by_zero: a parameter used as a denominator is zero
      - abnormal_initial_condition: initial compartments do not sum to N
      - incorrect_time_parameter: days is not a positive integer or dt not in (0, 1]
    """
    problems: List[ValidationResult] = []

    def add(kind: str, message: str) -> None:
        problems.append(ValidationResult(kind, message, False))

    population_ok = True
    if not _is_real(N):
        add("abnormal_population", f"population N must be a finite number, got {N!r}")
        population_ok = False
    elif N <= 0:
        add("abnormal_population", f"population N must be positive, got {N}")
        population_ok = False

    for name, value in rates.items():
        if not _is_real(value):
            add("non_numeric_value", f"parameter '{name}' must be a finite number, got {value!r}")
            continue
        if value < 0:
            add("negative_value", f"parameter '{name}' must be non-negative, got {value}")
        elif value > rate_upper:
            add(
                "out_of_range",
                f"parameter '{name}'={value} exceeds the plausible upper bound {rate_upper}",
            )
        if name in divisor_keys and value == 0:
            add(
                "division_by_zero",
                f"parameter '{name}' must be > 0 because it is a denominator "
                f"(e.g. R0 = beta/gamma); gamma=0 is not allowed",
            )

    numeric_init = True
    for name, value in initial.items():
        if not _is_real(value):
            add("non_numeric_value", f"initial count '{name}' must be a finite number, got {value!r}")
            numeric_init = False
        elif value < 0:
            add("negative_value", f"initial count '{name}' must be non-negative, got {value}")

    if numeric_init and population_ok:
        total = sum(initial.values())
        if abs(total - N) > 1e-6 * max(1.0, float(N)):
            add(
                "abnormal_initial_condition",
                f"initial compartments sum to {total}, but population N={N}",
            )

    if not _is_positive_integer(days):
        add("incorrect_time_parameter", f"simulation length days must be a positive integer, got {days!r}")
    if not _is_real(dt) or not (0 < float(dt) <= 1):
        add("incorrect_time_parameter", f"time step dt must satisfy 0 < dt <= 1 day, got {dt!r}")

    return problems


def raise_on_invalid(problems: List[ValidationResult]) -> None:
    """Raise ValueError with all invalid results joined into one message."""
    invalid = [p for p in problems if not p.isValid]
    if invalid:
        details = "; ".join(f"[{p.anomalyType}] {p.message}" for p in invalid)
        raise ValueError(f"Invalid model parameters: {details}")
