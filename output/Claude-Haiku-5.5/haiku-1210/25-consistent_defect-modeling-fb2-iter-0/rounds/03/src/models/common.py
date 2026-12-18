"""Shared validation and configuration helpers for the model modules."""

import math
import numbers
from typing import Any, Dict, Mapping, Optional


def merge_config(defaults: Mapping[str, Any],
                 config: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """Merge user configuration over defaults. ``None`` means all defaults."""
    if config is None:
        return dict(defaults)
    if not isinstance(config, Mapping):
        raise ValueError(f"configuration must be a dict or None, got {type(config).__name__}")
    merged = dict(defaults)
    merged.update(config)
    return merged


def require_number(name: str, value: Any) -> float:
    """Return value as float, raising ValueError if it is not a finite number."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number, got {value!r}")
    return float(value)


def require_nonnegative(name: str, value: Any) -> float:
    """Return value as float, raising ValueError if it is negative."""
    number = require_number(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {number:g}")
    return number


def require_positive(name: str, value: Any) -> float:
    """Return value as float, raising ValueError if it is not strictly positive."""
    number = require_number(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {number:g}")
    return number


def require_int(name: str, value: Any, minimum: int = 0) -> int:
    """Return value as int, raising ValueError if it is not an integer >= minimum."""
    if isinstance(value, bool) or not isinstance(value, numbers.Integral) or value < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}, got {value!r}")
    return int(value)


def require_days(days: Any) -> int:
    """Validate the simulation length in days (positive integer)."""
    if isinstance(days, bool) or not isinstance(days, numbers.Integral) or days <= 0:
        raise ValueError(f"simulation days must be a positive integer, got {days!r}")
    return int(days)


def steps_per_day(dt: Any) -> int:
    """Return the number of integration steps per day for step size dt (0 < dt <= 1)."""
    step = require_number("time step dt", dt)
    if step <= 0 or step > 1:
        raise ValueError(f"time step dt must satisfy 0 < dt <= 1 day, got {step:g}")
    return max(1, int(round(1.0 / step)))


def check_compartments(total: Any, compartments: Mapping[str, Any]) -> None:
    """Check that all compartments are non-negative and sum to the population N."""
    values = {name: require_nonnegative(name, value) for name, value in compartments.items()}
    total_value = require_positive("population N", total)
    compartment_sum = sum(values.values())
    if abs(compartment_sum - total_value) > 1e-6 * max(1.0, total_value):
        raise ValueError(
            f"initial compartments sum to {compartment_sum:g}, but population N = {total_value:g}")
