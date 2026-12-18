"""Shared helpers for the epidemic models: parameter validation, configuration
merging and a fixed-step RK4 integrator."""

import math
from collections.abc import Mapping
from typing import Callable, Dict, Tuple

import numpy as np

NUMERIC_TYPES = (int, float, np.integer, np.floating)


def check_finite_number(name: str, value) -> float:
    """Return ``value`` as float, raising ValueError if it is not a finite number."""
    if isinstance(value, bool) or not isinstance(value, NUMERIC_TYPES):
        raise ValueError(f"Parameter '{name}' must be a number, got {value!r}")
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"Parameter '{name}' must be finite, got {value}")
    return value


def check_non_negative(name: str, value) -> float:
    """Validate that a parameter is a finite, non-negative number (negative values rejected)."""
    value = check_finite_number(name, value)
    if value < 0:
        raise ValueError(f"Parameter '{name}' must be non-negative (negative value), got {value}")
    return value


def check_positive(name: str, value) -> float:
    """Validate that a parameter is a finite, strictly positive number."""
    value = check_finite_number(name, value)
    if value <= 0:
        raise ValueError(f"Parameter '{name}' must be positive, got {value}")
    return value


def check_rate_range(name: str, value, upper: float = 100.0) -> float:
    """Validate a non-negative rate that must also lie in a plausible range (out of range rejected)."""
    value = check_non_negative(name, value)
    if value > upper:
        raise ValueError(
            f"Parameter '{name}' = {value} is out of range [0, {upper}]"
        )
    return value


def check_time_parameters(days, dt) -> Tuple[int, float]:
    """Validate the simulation length (integer days) and the time step (in days).

    The time step must lie in (0, 1] and divide one day evenly so that daily
    output values are sampled exactly.
    """
    days_f = check_finite_number("days", days)
    if days_f <= 0 or days_f != int(days_f):
        raise ValueError(f"Time parameter 'days' must be a positive integer, got {days}")
    dt_f = check_finite_number("dt", dt)
    if not 0.0 < dt_f <= 1.0:
        raise ValueError(f"Time parameter 'dt' must lie in (0, 1] days, got {dt}")
    steps = 1.0 / dt_f
    if abs(steps - round(steps)) > 1e-9:
        raise ValueError(
            f"Time parameter 'dt' must divide one day evenly (1/dt integer), got {dt}"
        )
    return int(days_f), dt_f


def check_population(N, **compartments) -> None:
    """Validate population size and initial compartment values.

    Each keyword argument is an initial compartment count (e.g. S=9999). All
    must be non-negative, no larger than N, and sum to N.
    """
    N = check_positive("N", N)
    total = 0.0
    for name, value in compartments.items():
        v = check_finite_number(f"{name}0", value)
        if v < 0:
            raise ValueError(f"Initial condition '{name}0' must be non-negative, got {v}")
        if v > N:
            raise ValueError(f"Initial condition '{name}0' = {v} exceeds population N = {N}")
        total += v
    if abs(total - N) > 1e-6 * max(1.0, N):
        raise ValueError(
            f"Initial conditions sum to {total} but population N = {N}"
        )


def merge_config(defaults: Dict, config) -> Dict:
    """Return a new dict with ``config`` values overriding ``defaults``."""
    if config is None:
        return dict(defaults)
    if not isinstance(config, Mapping):
        raise ValueError(f"config must be a dict or None, got {type(config).__name__}")
    merged = dict(defaults)
    merged.update(config)
    return merged


def safe_ratio(numerator: float, denominator: float) -> float:
    """Divide without raising ZeroDivisionError.

    Returns +inf for a positive numerator over zero, and NaN for 0/0.
    """
    if denominator == 0:
        return math.inf if numerator > 0 else math.nan
    return numerator / denominator


def rk4_integrate(deriv: Callable, y0, days: int, dt: float) -> np.ndarray:
    """Integrate dy/dt = deriv(y) with classical RK4.

    The internal step is ``dt`` days; the state is returned once per day.

    Returns
    -------
    numpy.ndarray of shape (days + 1, n_states); row k is the state on day k.
    """
    y = np.asarray(y0, dtype=float).copy()
    steps_per_day = int(round(1.0 / dt))
    h = 1.0 / steps_per_day
    out = np.empty((days + 1, y.size))
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(steps_per_day):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            # Compartment counts cannot be negative; clip numerical undershoot.
            y = np.maximum(y, 0.0)
        out[day] = y
    return out
