"""Shared helpers: configuration merging, time stepping and RK4 integration."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence

import numpy as np


def merge_config(defaults: Mapping, config: Mapping | None) -> dict:
    """Return a new dict with ``config`` values overriding ``defaults``."""
    merged = dict(defaults)
    if config:
        merged.update(config)
    return merged


def fill_initial_condition(
    cfg: dict,
    given: Mapping,
    key: str,
    total_key: str = "N",
    others: Sequence[str] = (),
) -> dict:
    """Set ``cfg[key] = cfg[total_key] - sum(others)`` unless the user gave ``key``."""
    if key in given:
        return cfg
    try:
        cfg[key] = cfg[total_key] - sum(cfg[name] for name in others)
    except (TypeError, KeyError):
        pass  # the validator reports the underlying problem
    return cfg


def current_params(obj, keys: Sequence[str]) -> dict:
    """Read the current attribute values for ``keys`` from ``obj``."""
    return {key: getattr(obj, key) for key in keys}


def steps_per_day(dt: float) -> int:
    """Number of integration sub-steps per simulated day for step size ``dt``."""
    try:
        value = float(dt)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"time step dt must be a number, got {dt!r}") from exc
    if not math.isfinite(value) or value <= 0 or value > 1:
        raise ValueError(f"time step dt must satisfy 0 < dt <= 1, got {dt}")
    return max(1, int(round(1.0 / value)))


def rk4_integrate(
    rhs: Callable[[np.ndarray], np.ndarray],
    y0: Sequence[float],
    days: int,
    dt: float = 1.0,
) -> np.ndarray:
    """Integrate ``dy/dt = rhs(y)`` with classical RK4.

    Returns an array of shape (days + 1, n) with the state at every whole day.
    Values are clipped at zero to keep compartments non-negative.
    """
    steps = steps_per_day(dt)
    h = 1.0 / steps
    y = np.asarray(y0, dtype=float).copy()
    n_days = int(days)
    out = np.empty((n_days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(n_days):
        for _ in range(steps):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        out[day + 1] = y
    return out
