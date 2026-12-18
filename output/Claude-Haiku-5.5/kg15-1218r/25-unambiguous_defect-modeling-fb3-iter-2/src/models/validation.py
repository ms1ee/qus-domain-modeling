"""Parameter and consistency validation helpers shared by all epidemic models."""

from __future__ import annotations

import math
from typing import Mapping


def to_float(name: str, value) -> float:
    """Convert ``value`` to a finite float or raise ValueError."""
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return result


def check_positive(name: str, value) -> float:
    """Ensure the value is a strictly positive finite number."""
    result = to_float(name, value)
    if result <= 0.0:
        raise ValueError(f"{name} must be positive, got {result}")
    return result


def check_nonnegative(name: str, value) -> float:
    """Ensure the value is a non-negative finite number."""
    result = to_float(name, value)
    if result < 0.0:
        raise ValueError(f"{name} must be non-negative, got {result}")
    return result


def check_probability(name: str, value) -> float:
    """Ensure the value lies in the closed interval [0, 1]."""
    result = to_float(name, value)
    if not 0.0 <= result <= 1.0:
        raise ValueError(f"{name} must lie in [0, 1], got {result}")
    return result


def check_days(days) -> int:
    """Ensure the simulation length is a positive integer number of days."""
    value = to_float("days", days)
    if value < 1 or not value.is_integer():
        raise ValueError(f"days must be a positive integer, got {days}")
    return int(value)


def check_dt(dt) -> float:
    """Ensure the time step is positive and does not exceed one day."""
    value = check_positive("dt", dt)
    if value > 1.0:
        raise ValueError(f"dt must not exceed 1 day, got {value}")
    return value


def check_population(total_population, compartments: Mapping[str, float],
                     tol: float = 1e-6) -> None:
    """Check that all compartments are non-negative and sum to the population."""
    total = 0.0
    for name, value in compartments.items():
        total += check_nonnegative(name, value)
    if abs(total - total_population) > tol * max(1.0, float(total_population)):
        raise ValueError(
            f"initial compartments must sum to N={total_population}, got {total}")
