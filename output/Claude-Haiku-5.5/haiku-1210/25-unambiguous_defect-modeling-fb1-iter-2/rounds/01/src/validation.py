"""Input validation and result-consistency helpers."""

from __future__ import annotations

import math
from typing import Dict, List, Mapping, Tuple

import numpy as np


class ValidationError(ValueError):
    """Raised when a parameter or dataset fails validation (a ValueError)."""


def to_finite_float(name: str, value: object) -> float:
    """Convert ``value`` to a finite float or raise ValidationError."""
    if isinstance(value, bool):
        raise ValidationError(f"{name} must be a number, got boolean {value!r}")
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValidationError(f"{name} must be finite, got {value!r}")
    return number


def require_non_negative(name: str, value: object) -> float:
    """Validate a non-negative number."""
    number = to_finite_float(name, value)
    if number < 0:
        raise ValidationError(f"{name} must be >= 0, got {number}")
    return number


def require_positive(name: str, value: object) -> float:
    """Validate a strictly positive number."""
    number = to_finite_float(name, value)
    if number <= 0:
        raise ValidationError(f"{name} must be > 0, got {number}")
    return number


def require_probability(name: str, value: object) -> float:
    """Validate a number in the closed interval [0, 1]."""
    number = to_finite_float(name, value)
    if not 0.0 <= number <= 1.0:
        raise ValidationError(f"{name} must lie in [0, 1], got {number}")
    return number


def require_time_settings(days: object, dt: object) -> Tuple[int, float]:
    """Validate the simulation length (positive integer days) and step size (0 < dt <= 1)."""
    days_f = to_finite_float("days", days)
    if days_f < 1 or abs(days_f - round(days_f)) > 1e-9:
        raise ValidationError(f"days must be a positive integer, got {days}")
    dt_f = to_finite_float("dt", dt)
    if not 0.0 < dt_f <= 1.0:
        raise ValidationError(f"dt must satisfy 0 < dt <= 1 day, got {dt}")
    return int(round(days_f)), dt_f


def require_population_split(
    total: object, compartments: Mapping[str, object], tolerance: float = 0.5
) -> Dict[str, float]:
    """Check that non-negative compartments sum to the total population."""
    total_f = require_positive("N", total)
    values = {key: require_non_negative(key, val) for key, val in compartments.items()}
    summed = sum(values.values())
    if abs(summed - total_f) > max(tolerance, 1e-6 * total_f):
        raise ValidationError(
            f"initial compartments sum to {summed}, but N = {total_f}"
        )
    return values


def check_series(name: str, values: object) -> List[str]:
    """Return a list of issue descriptions for a numeric series (empty if clean)."""
    arr = np.asarray(values, dtype=float)
    issues: List[str] = []
    if arr.size == 0:
        issues.append(f"{name}: empty series")
        return issues
    if not np.all(np.isfinite(arr)):
        issues.append(f"{name}: contains non-finite values")
    if np.any(arr < -1e-9):
        issues.append(f"{name}: contains negative values (min={np.nanmin(arr):.4g})")
    return issues


def check_mass_conservation(
    series: Mapping[str, np.ndarray], total: float, rel_tol: float = 1e-4
) -> List[str]:
    """Check that the sum of all compartments equals the total population."""
    stacked = sum(np.asarray(values, dtype=float) for values in series.values())
    deviation = float(np.max(np.abs(stacked - total)))
    if deviation > max(rel_tol * total, 1e-6):
        return [f"population not conserved: max deviation {deviation:.4g}"]
    return []
