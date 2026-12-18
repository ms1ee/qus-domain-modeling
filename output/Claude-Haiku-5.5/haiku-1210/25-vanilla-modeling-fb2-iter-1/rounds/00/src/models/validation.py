"""Parameter validation for the infectious disease models.

Detected anomaly types include: negative values, out-of-range parameters,
abnormal (non-numeric or inconsistent) initial conditions, incorrect time
parameters, abnormal population values and zero/undefined denominators.
"""

from __future__ import annotations

import math
import numbers
from dataclasses import dataclass
from typing import Any, Dict, Iterable, Optional

MAX_RATE = 100.0
MAX_POPULATION = 1.0e10
MAX_DAYS = 100_000
_SUM_REL_TOL = 1.0e-6


@dataclass
class ValidationResult:
    """Outcome of a parameter validation run."""

    isValid: bool
    errorMessage: str


def _is_real(value: Any) -> bool:
    """Return True for finite real numbers (booleans are rejected)."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        return False
    return math.isfinite(float(value))


def check_population(n: Any) -> Optional[str]:
    """Check the total population N. Returns an error message or None."""
    if not _is_real(n):
        return f"population N must be a finite number, got {n!r}"
    if float(n) <= 0:
        return f"population N must be positive, got {n}"
    if float(n) > MAX_POPULATION:
        return f"population N={n} is abnormally large (maximum {MAX_POPULATION:g})"
    return None


def check_rate(
    name: str,
    value: Any,
    allow_zero: bool = True,
    upper: float = MAX_RATE,
    hint: str = "",
) -> Optional[str]:
    """Check a rate-like parameter for type, sign, zero and range."""
    if not _is_real(value):
        return f"{name} must be a finite number, got {value!r}"
    if float(value) < 0:
        return f"{name} must be non-negative, got {value} (negative values are not allowed)"
    if float(value) == 0 and not allow_zero:
        message = f"{name} must be positive, got 0"
        return f"{message} ({hint})" if hint else message
    if float(value) > upper:
        return f"{name}={value} is out of range (expected 0 <= {name} <= {upper:g})"
    return None


def check_initial_conditions(n: Any, values: Dict[str, Any]) -> Optional[str]:
    """Check that initial compartment counts are valid and sum to N."""
    for name, value in values.items():
        if not _is_real(value):
            return f"initial condition {name} must be a finite number, got {value!r}"
        if float(value) < 0:
            return f"initial condition {name}={value} is negative"
    total = sum(float(v) for v in values.values())
    population = float(n)
    if abs(total - population) > _SUM_REL_TOL * max(1.0, population):
        return (
            f"initial conditions sum to {total:g}, which does not match "
            f"population N={population:g}"
        )
    return None


def check_time(days: Any, dt: Any) -> Optional[str]:
    """Check simulation length and time step."""
    if not (_is_real(days) and float(days).is_integer() and float(days) > 0):
        return f"simulation days must be a positive integer, got {days!r}"
    if float(days) > MAX_DAYS:
        return f"simulation days={days} exceeds the maximum of {MAX_DAYS}"
    if not _is_real(dt):
        return f"time step dt must be a finite number, got {dt!r}"
    if not 0 < float(dt) <= 1:
        return f"time step dt must satisfy 0 < dt <= 1 day, got {dt}"
    return None


def validate_config(
    cfg: Dict[str, Any],
    nonnegative: Iterable[str] = (),
    positive: Iterable[str] = (),
    compartments: Iterable[str] = (),
    zero_hints: Optional[Dict[str, str]] = None,
    upper_limits: Optional[Dict[str, float]] = None,
) -> ValidationResult:
    """Validate a generic compartment-model configuration.

    Collects all detected errors and returns them joined by ``"; "``.
    """
    zero_hints = zero_hints or {}
    upper_limits = upper_limits or {}
    errors = []

    population = cfg.get("N")
    population_error = check_population(population)
    if population_error:
        errors.append(population_error)

    for name in nonnegative:
        message = check_rate(name, cfg.get(name), allow_zero=True,
                             upper=upper_limits.get(name, MAX_RATE))
        if message:
            errors.append(message)

    for name in positive:
        message = check_rate(name, cfg.get(name), allow_zero=False,
                             upper=upper_limits.get(name, MAX_RATE),
                             hint=zero_hints.get(name, ""))
        if message:
            errors.append(message)

    compartment_names = list(compartments)
    if compartment_names and population_error is None:
        values = {name: cfg.get(name) for name in compartment_names}
        message = check_initial_conditions(population, values)
        if message:
            errors.append(message)

    time_error = check_time(cfg.get("days"), cfg.get("dt"))
    if time_error:
        errors.append(time_error)

    return ValidationResult(isValid=not errors, errorMessage="; ".join(errors))


def validate_sir_config(cfg: Dict[str, Any]) -> ValidationResult:
    """Validate SIR parameters, including the gamma=0 edge case."""
    return validate_config(
        cfg,
        nonnegative=("beta",),
        positive=("gamma",),
        compartments=("S0", "I0", "R0"),
        zero_hints={"gamma": "gamma=0 makes the basic reproduction number R0=beta/gamma undefined"},
    )


def raise_if_invalid(result: ValidationResult) -> None:
    """Raise ValueError with the validation message when the result is invalid."""
    if not result.isValid:
        raise ValueError(result.errorMessage)
