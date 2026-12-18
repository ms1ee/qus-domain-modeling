"""Parameter, initial-condition and time validation for all models and data.

Detected anomaly types:
    negative value, out-of-range parameter, abnormal initial condition,
    incorrect time parameter, abnormal population value, non-finite value.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Mapping, Optional

MAX_RATE = 1000.0
MAX_POPULATION = 1e12


@dataclass(frozen=True)
class ValidationRule:
    """Description of one validation rule."""

    rule_name: str
    anomaly_type: str
    description: str


@dataclass
class ValidationResult:
    """Outcome of a validation run."""

    is_valid: bool
    error_message: str = ""


VALIDATION_RULES = (
    ValidationRule("non_negative_values", "negative value",
                   "rates and compartment values must be >= 0"),
    ValidationRule("rate_range", "out-of-range parameter",
                   f"rates must not exceed {MAX_RATE:g} per day"),
    ValidationRule("initial_conditions", "abnormal initial condition",
                   "initial compartments must sum to the total population N"),
    ValidationRule("time_parameters", "incorrect time parameter",
                   "days must be a positive integer; 0 < dt <= 1 with 1/dt integer"),
    ValidationRule("population", "abnormal population value",
                   "N must be a finite positive number"),
    ValidationRule("finite_values", "non-finite value",
                   "NaN and infinite values are rejected"),
)


def is_finite_number(value) -> bool:
    """True if ``value`` can be converted to a finite float."""
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def _check_value(errors: list, model_name: str, kind: str, name: str, value,
                 upper: Optional[float] = None) -> None:
    """Append messages for a single non-negative (optionally bounded) value."""
    label = f"{model_name}: {kind} '{name}'"
    if not is_finite_number(value):
        errors.append(f"[non-finite] {label} is not a finite number ({value!r})")
    elif float(value) < 0:
        errors.append(f"[negative] {label} must be non-negative, got {value}")
    elif upper is not None and float(value) > upper:
        errors.append(f"[out-of-range] {label} = {value} exceeds the limit {upper:g}")


def validate_model_inputs(model_name: str, population, rates: Mapping, initial: Mapping,
                          days, dt, check_initial_sum: bool = True) -> ValidationResult:
    """Validate a compartment-model configuration.

    Args:
        model_name: Name used in messages (e.g. "SIR").
        population: Total population N.
        rates: Mapping of rate parameter names to values.
        initial: Mapping of initial compartment names to values.
        days: Number of simulated days.
        dt: Time step.
        check_initial_sum: Whether initial compartments must sum to N.

    Returns:
        ``ValidationResult`` whose ``error_message`` joins all problems found.
    """
    errors = []
    pop_ok = is_finite_number(population) and float(population) > 0
    if not is_finite_number(population):
        errors.append(f"[population] {model_name}: total population N must be a finite number, got {population!r}")
    elif float(population) <= 0:
        errors.append(f"[population] {model_name}: total population N must be positive, got {population}")
    elif float(population) > MAX_POPULATION:
        errors.append(f"[population] {model_name}: total population N={population} is unreasonably large")

    for name, value in rates.items():
        _check_value(errors, model_name, "parameter", name, value, upper=MAX_RATE)
    for name, value in initial.items():
        _check_value(errors, model_name, "initial condition", name, value)

    if (pop_ok and check_initial_sum and initial
            and all(is_finite_number(v) for v in initial.values())):
        total = sum(float(v) for v in initial.values())
        if not math.isclose(total, float(population), rel_tol=1e-9, abs_tol=1e-6):
            errors.append(f"[initial-condition] {model_name}: initial compartments sum to "
                          f"{total:g}, but N = {population}")

    if not is_finite_number(days) or not float(days).is_integer() or float(days) <= 0:
        errors.append(f"[time] {model_name}: days must be a positive integer, got {days!r}")
    if not is_finite_number(dt) or not (0 < float(dt) <= 1):
        errors.append(f"[time] {model_name}: dt must satisfy 0 < dt <= 1, got {dt!r}")
    else:
        inverse = 1.0 / float(dt)
        if abs(inverse - round(inverse)) > 1e-6:
            errors.append(f"[time] {model_name}: 1/dt must be an integer so that days align "
                          f"with the time grid, got dt={dt}")
    return ValidationResult(not errors, "; ".join(errors))


def ensure_valid(result: ValidationResult) -> ValidationResult:
    """Raise ``ValueError`` with the error message if ``result`` is invalid."""
    if not result.is_valid:
        raise ValueError(result.error_message)
    return result
