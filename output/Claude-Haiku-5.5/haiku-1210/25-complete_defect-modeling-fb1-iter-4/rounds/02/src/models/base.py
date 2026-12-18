"""Shared helpers: configuration merging, parameter checks and an RK4 integrator."""

from __future__ import annotations

import math
from typing import Any, Callable, Dict, Mapping, Optional, Sequence

import numpy as np


def merge_config(
    defaults: Mapping[str, Any], config: Optional[Mapping[str, Any]]
) -> Dict[str, Any]:
    """Return a new dict where values in ``config`` override ``defaults``.

    Raises:
        ValueError: if ``config`` is neither None nor a mapping.
    """
    if config is None:
        return dict(defaults)
    if not isinstance(config, Mapping):
        raise ValueError(f"config must be a dict or None, got {type(config).__name__}")
    merged = dict(defaults)
    merged.update(config)
    return merged


def as_float(
    name: str, value: Any, minimum: Optional[float] = None, strict: bool = False
) -> float:
    """Convert ``value`` to a finite float and check its lower bound.

    Raises:
        ValueError: when the value is not numeric, not finite, or out of bounds.
    """
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got bool")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite, got {value!r}")
    if minimum is not None:
        if strict and result <= minimum:
            raise ValueError(f"{name} must be greater than {minimum}, got {value!r}")
        if not strict and result < minimum:
            raise ValueError(f"{name} must be at least {minimum}, got {value!r}")
    return result


def as_nonnegative(name: str, value: Any) -> float:
    """Return ``value`` as a float that is >= 0."""
    return as_float(name, value, minimum=0.0)


def as_positive(name: str, value: Any) -> float:
    """Return ``value`` as a float that is > 0."""
    return as_float(name, value, minimum=0.0, strict=True)


def as_positive_int(name: str, value: Any) -> int:
    """Return ``value`` as a strictly positive integer.

    Raises:
        ValueError: if the value is not an integer or is not positive.
    """
    if isinstance(value, bool):
        raise ValueError(f"{name} must be an integer, got bool")
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        value = int(value)
    if not isinstance(value, (int, np.integer)):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if value <= 0:
        raise ValueError(f"{name} must be positive, got {value!r}")
    return int(value)


def check_time_step(dt: Any) -> float:
    """Validate an integration step size measured in days (0 < dt <= 1)."""
    step = as_positive("dt", dt)
    if step > 1.0:
        raise ValueError(f"dt must not exceed 1 day, got {dt!r}")
    return step


def check_initial_sum(values: Mapping[str, float], population: int) -> None:
    """Check that the initial compartments add up to the total population.

    Raises:
        ValueError: when the sum differs from ``population``.
    """
    total = float(sum(values.values()))
    if abs(total - population) > 1e-6 * max(1.0, float(population)):
        raise ValueError(
            f"initial compartments {dict(values)} sum to {total}, expected N={population}"
        )


def resolve_susceptible(
    cfg: Mapping[str, Any], population: int, other_keys: Sequence[str]
) -> float:
    """Return the initial susceptible count.

    If ``S0`` is given it is used; otherwise it is ``N`` minus the other
    initial compartments listed in ``other_keys``.

    Raises:
        ValueError: when the explicit or derived value is invalid.
    """
    if cfg.get("S0") is not None:
        return as_nonnegative("S0", cfg["S0"])
    others = sum(as_nonnegative(key, cfg[key]) for key in other_keys)
    remaining = population - others
    if remaining < 0:
        raise ValueError(
            f"initial non-susceptible compartments ({others}) exceed population {population}"
        )
    return float(remaining)


def rk4_integrate(
    rhs: Callable[[float, np.ndarray], np.ndarray],
    y0: Sequence[float],
    days: int,
    dt: float,
) -> np.ndarray:
    """Integrate an ODE system with the classical fourth-order Runge-Kutta method.

    Args:
        rhs: function ``rhs(t, y)`` returning dy/dt as a numpy array.
        y0: initial state vector.
        days: number of simulated days.
        dt: step size in days; the step is rounded to 1/k days.

    Returns:
        Array of shape (days + 1, n) with the state at every integer day.

    Raises:
        ValueError: if the solution becomes non-finite (numerical divergence).
    """
    steps_per_day = max(1, int(round(1.0 / dt)))
    h = 1.0 / steps_per_day
    y = np.asarray(y0, dtype=float).copy()
    out = np.zeros((days + 1, y.size), dtype=float)
    out[0] = y
    t = 0.0
    for day in range(1, days + 1):
        for _ in range(steps_per_day):
            k1 = rhs(t, y)
            k2 = rhs(t + h / 2.0, y + h / 2.0 * k1)
            k3 = rhs(t + h / 2.0, y + h / 2.0 * k2)
            k4 = rhs(t + h, y + h * k3)
            y = y + h / 6.0 * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            # compartments can never be negative; clip round-off
            y = np.maximum(y, 0.0)
            t += h
        out[day] = y
    if not np.all(np.isfinite(out)):
        raise ValueError("numerical integration diverged; reduce dt or the rates")
    return out
