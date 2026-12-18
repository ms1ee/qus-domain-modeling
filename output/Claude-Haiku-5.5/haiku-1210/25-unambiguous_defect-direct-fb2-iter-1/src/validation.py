"""Shared validation helpers: parameter checks, config merging and consistency checks.

Every validator raises ``ValueError`` with a descriptive message so that callers
can report problems instead of crashing.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

import numpy as np

COMPARTMENT_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


def as_float(name: str, value: Any) -> float:
    """Convert ``value`` to a finite float or raise ``ValueError``."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got boolean {value!r}")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return result


def check_nonnegative(name: str, value: Any) -> float:
    """Return ``value`` as float if it is >= 0."""
    result = as_float(name, value)
    if result < 0:
        raise ValueError(f"{name} must be non-negative, got {result}")
    return result


def check_positive(name: str, value: Any) -> float:
    """Return ``value`` as float if it is > 0."""
    result = as_float(name, value)
    if result <= 0:
        raise ValueError(f"{name} must be positive, got {result}")
    return result


def check_fraction(name: str, value: Any) -> float:
    """Return ``value`` as float if it lies in [0, 1]."""
    result = check_nonnegative(name, value)
    if result > 1.0:
        raise ValueError(f"{name} must lie in [0, 1], got {result}")
    return result


def check_count(name: str, value: Any, minimum: int = 0) -> int:
    """Return ``value`` as an integer >= ``minimum``."""
    result = as_float(name, value)
    if result < minimum or not result.is_integer():
        raise ValueError(f"{name} must be an integer >= {minimum}, got {value!r}")
    return int(result)


def check_days(value: Any) -> int:
    """Validate a simulation length in days (integer >= 1)."""
    return check_count("days", value, minimum=1)


def check_dt(value: Any) -> float:
    """Validate a time step in days (0 < dt <= 1)."""
    dt = as_float("dt", value)
    if not 0.0 < dt <= 1.0:
        raise ValueError(f"dt must satisfy 0 < dt <= 1 day, got {dt}")
    return dt


def check_compartments(population: Any, **compartments: Any) -> None:
    """Check that initial compartments are non-negative and sum to at most N."""
    total_population = check_positive("N", population)
    total = 0.0
    for name, value in compartments.items():
        total += check_nonnegative(name, value)
    if total > total_population * (1.0 + 1e-9):
        raise ValueError(
            f"initial compartments sum to {total}, exceeding population N={total_population}"
        )


def merge_config(defaults: Mapping, config: Any) -> dict:
    """Merge a user configuration over defaults; ``None`` means all defaults."""
    if config is None:
        return dict(defaults)
    if not isinstance(config, Mapping):
        raise ValueError("config must be a mapping (dict) or None")
    merged = dict(defaults)
    merged.update(config)
    return merged


def check_consistency(series: Mapping[str, Any], population: float,
                      tolerance: float = 1e-3) -> list[str]:
    """Result-data consistency check.

    Verifies that all compartment series are finite, non-negative (within a
    small tolerance) and that their sum stays equal to ``population``.

    Returns a list of human-readable issue strings (empty when consistent).
    """
    issues: list[str] = []
    arrays = {
        key: np.asarray(value, dtype=float)
        for key, value in series.items()
        if key in COMPARTMENT_NAMES
    }
    if not arrays:
        return ["no compartment series supplied"]

    shapes = {arr.shape for arr in arrays.values()}
    if len(shapes) != 1:
        return [f"compartment series have inconsistent shapes: {sorted(shapes)}"]

    limit = tolerance * population
    for key, arr in arrays.items():
        if not np.all(np.isfinite(arr)):
            issues.append(f"{key} contains non-finite values")
        elif np.any(arr < -limit):
            issues.append(f"{key} contains negative values (min {arr.min():.4g})")

    total = np.sum(list(arrays.values()), axis=0)
    deviation = float(np.max(np.abs(total - population)))
    if deviation > limit:
        issues.append(f"compartment totals deviate from N by up to {deviation:.4g}")
    return issues
