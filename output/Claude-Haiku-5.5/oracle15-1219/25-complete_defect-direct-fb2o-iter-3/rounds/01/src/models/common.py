"""Shared helpers for the epidemic models: configuration merging, parameter
validation and a fixed-step fourth-order Runge-Kutta integrator."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from typing import Any, Dict, Optional, Sequence, Tuple

import numpy as np

DerivativeFunc = Callable[[float, np.ndarray], np.ndarray]


def merge_config(defaults: Mapping[str, Any], config: Any) -> Dict[str, Any]:
    """Return a new dict where ``config`` values override ``defaults``.

    Unknown keys in ``config`` are kept so that callers can pass extra values.

    Raises:
        ValueError: if ``config`` is neither None nor a mapping.
    """
    merged: Dict[str, Any] = dict(defaults)
    if config is None:
        return merged
    if not isinstance(config, Mapping):
        raise ValueError("config must be a mapping of parameter names to values")
    merged.update(config)
    return merged


def check_number(name: str, value: Any, minimum: Optional[float] = None,
                 strict: bool = False) -> float:
    """Validate that ``value`` is a finite number, optionally bounded below.

    Args:
        name: parameter name used in error messages.
        value: value to validate.
        minimum: lower bound (inclusive unless ``strict``).
        strict: if True the bound is exclusive.

    Returns:
        The value converted to float.

    Raises:
        ValueError: if the value is not a finite number or violates the bound.
    """
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got bool")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    if minimum is not None:
        if strict and number <= minimum:
            raise ValueError(f"{name} must be greater than {minimum}, got {value!r}")
        if not strict and number < minimum:
            raise ValueError(f"{name} must be >= {minimum}, got {value!r}")
    return number


def check_integer(name: str, value: Any, minimum: float) -> int:
    """Validate that ``value`` is an integer >= ``minimum``."""
    number = check_number(name, value, minimum=minimum)
    if not number.is_integer():
        raise ValueError(f"{name} must be an integer, got {value!r}")
    return int(number)


def check_time_settings(days: Any, dt: Any) -> Tuple[int, float]:
    """Validate the simulation length in days and the integration step ``dt``."""
    n_days = check_integer("days", days, minimum=1)
    step = check_number("dt", dt, minimum=0, strict=True)
    return n_days, step


def check_population_split(total: float, parts: Mapping[str, float]) -> None:
    """Ensure that the initial compartments add up to the total population.

    Raises:
        ValueError: if the sum differs from ``total`` beyond a small tolerance.
    """
    parts_sum = float(sum(parts.values()))
    if abs(parts_sum - total) > 1e-6 * max(1.0, total):
        detail = ", ".join(f"{k}={v:g}" for k, v in parts.items())
        raise ValueError(f"initial compartments ({detail}) must sum to N={total:g}")


def integrate(deriv: DerivativeFunc, y0: Sequence[float], days: int,
              dt: float) -> np.ndarray:
    """Integrate an ODE system with classical RK4 and sample it once per day.

    Args:
        deriv: function ``deriv(t, y) -> dy/dt`` returning a numpy array.
        y0: initial state vector.
        days: number of simulated days.
        dt: integration step in days.

    Returns:
        Array of shape (days + 1, len(y0)); row k is the state at day k.

    Raises:
        ValueError: if the initial state is not finite.
        RuntimeError: if the integration diverges (non-finite values appear).
    """
    state = np.asarray(y0, dtype=float).copy()
    if not np.all(np.isfinite(state)):
        raise ValueError("initial state must be finite")
    h = float(dt)
    n_steps = int(math.ceil(days / h - 1e-9))
    trajectory = np.empty((n_steps + 1, state.size))
    trajectory[0] = state
    for k in range(n_steps):
        t = k * h
        k1 = deriv(t, state)
        k2 = deriv(t + h / 2.0, state + h / 2.0 * k1)
        k3 = deriv(t + h / 2.0, state + h / 2.0 * k2)
        k4 = deriv(t + h, state + h * k3)
        # Compartments are counts, so negative excursions are clipped to zero.
        state = np.maximum(state + h / 6.0 * (k1 + 2 * k2 + 2 * k3 + k4), 0.0)
        if not np.all(np.isfinite(state)):
            raise RuntimeError("numerical integration diverged; reduce dt")
        trajectory[k + 1] = state
    sample = np.minimum(np.rint(np.arange(days + 1) / h).astype(int), n_steps)
    return trajectory[sample]
