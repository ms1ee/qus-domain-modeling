"""Validation helpers: parameter checks, time-step checks and result consistency checks."""

from __future__ import annotations

import math
from collections.abc import Mapping
from numbers import Real

import numpy as np


def _as_finite_float(name: str, value: object) -> float:
    """Convert ``value`` to a finite float or raise ``ValueError``."""
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a real number, got {value!r}")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return result


def check_positive(name: str, value: object) -> float:
    """Return ``value`` as float if it is strictly positive."""
    result = _as_finite_float(name, value)
    if result <= 0.0:
        raise ValueError(f"{name} must be positive, got {result}")
    return result


def check_non_negative(name: str, value: object) -> float:
    """Return ``value`` as float if it is zero or positive."""
    result = _as_finite_float(name, value)
    if result < 0.0:
        raise ValueError(f"{name} must be non-negative, got {result}")
    return result


def check_probability(name: str, value: object) -> float:
    """Return ``value`` as float if it lies in [0, 1]."""
    result = check_non_negative(name, value)
    if result > 1.0:
        raise ValueError(f"{name} must lie in [0, 1], got {result}")
    return result


def check_days(days: object) -> int:
    """Validate a simulation length given in days (positive integer)."""
    value = _as_finite_float("days", days)
    if value < 1 or not value.is_integer():
        raise ValueError(f"days must be a positive integer, got {days!r}")
    return int(value)


def check_time_step(dt: object) -> float:
    """Validate a time step; ``1/dt`` must be a positive integer so that days align."""
    value = _as_finite_float("dt", dt)
    if not 0.0 < value <= 1.0:
        raise ValueError(f"dt must lie in (0, 1], got {value}")
    if abs(round(1.0 / value) * value - 1.0) > 1e-9:
        raise ValueError(f"1/dt must be an integer, got dt={value}")
    return value


def steps_per_day(dt: object) -> int:
    """Number of integration sub-steps per simulated day for step size ``dt``."""
    return int(round(1.0 / check_time_step(dt)))


def resolve_susceptible(population: object, s0: object,
                        others: Mapping[str, object]) -> float:
    """Return the initial susceptible count.

    If ``s0`` is None it is derived as ``population - sum(others)``. Otherwise the
    supplied value is checked so that all initial compartments add up to the population.
    """
    population_value = check_positive("N", population)
    others_total = 0.0
    for key, value in others.items():
        others_total += check_non_negative(key, value)
    if s0 is None:
        s0_value = population_value - others_total
    else:
        s0_value = s0
    s0_value = check_non_negative("S0", s0_value)
    total = s0_value + others_total
    if abs(total - population_value) > 1e-6 * population_value:
        raise ValueError(
            f"initial compartments sum to {total:.4f}, but N = {population_value:.4f}")
    return float(s0_value)


def check_consistency(compartments: Mapping[str, object], population: float | None,
                      rel_tol: float = 1e-6) -> list[str]:
    """Check a set of compartment arrays for finiteness, non-negativity and mass balance.

    Returns a list of human-readable issue descriptions (empty if all checks pass).
    """
    issues: list[str] = []
    total: np.ndarray | None = None
    for name, values in compartments.items():
        arr = np.asarray(values, dtype=float)
        if not np.all(np.isfinite(arr)):
            issues.append(f"{name} contains non-finite values")
        if arr.size and np.min(arr) < -1e-9:
            issues.append(f"{name} contains negative values (min={np.min(arr):.4g})")
        total = arr.copy() if total is None else total + arr
    if total is not None and population is not None and total.size:
        deviation = float(np.max(np.abs(total - population)))
        if deviation > rel_tol * max(population, 1.0):
            issues.append(f"mass balance violated: max deviation from N is {deviation:.4g}")
    return issues
