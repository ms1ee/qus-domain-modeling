"""Shared helpers for the epidemic models.

Provides configuration merging, parameter validation, population consistency
checks and a fixed-step fourth-order Runge-Kutta integrator that samples the
state once per day.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping

import numpy as np


def merge_config(defaults: Mapping, config) -> dict:
    """Return a new dict with ``defaults`` overridden by ``config``.

    Args:
        defaults: Default parameter mapping.
        config: User configuration mapping, or ``None`` for the defaults.

    Returns:
        A fresh dictionary; the inputs are never modified.

    Raises:
        ValueError: If ``config`` is neither ``None`` nor a mapping.
    """
    if config is None:
        return dict(defaults)
    if not isinstance(config, Mapping):
        raise ValueError(
            f"config must be a mapping or None, got {type(config).__name__}"
        )
    merged = dict(defaults)
    merged.update(config)
    return merged


def get_float(cfg: Mapping, key: str, minimum: float | None = None,
              strict: bool = False) -> float:
    """Read a finite float from a configuration mapping and check its bound.

    Args:
        cfg: Configuration mapping.
        key: Name of the parameter.
        minimum: Optional lower bound.
        strict: If True the value must be strictly greater than ``minimum``.

    Returns:
        The parameter value as ``float``.

    Raises:
        ValueError: If the value is missing, not numeric, not finite or
            violates the bound.
    """
    if key not in cfg or cfg[key] is None:
        raise ValueError(f"missing value for config key '{key}'")
    try:
        value = float(cfg[key])
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"'{key}' must be a number, got {cfg[key]!r}"
        ) from exc
    if not math.isfinite(value):
        raise ValueError(f"'{key}' must be finite, got {value}")
    if minimum is not None:
        violated = value <= minimum if strict else value < minimum
        if violated:
            op = ">" if strict else ">="
            raise ValueError(f"'{key}' must be {op} {minimum}, got {value}")
    return value


def validate_days(days) -> int:
    """Validate the simulation length and return it as an ``int``.

    Raises:
        ValueError: If ``days`` is not a positive whole number.
    """
    try:
        value = float(days)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"days must be a positive integer, got {days!r}"
        ) from exc
    if not math.isfinite(value) or value <= 0 or value != int(value):
        raise ValueError(f"days must be a positive integer, got {days!r}")
    return int(value)


def validate_dt(dt) -> int:
    """Validate a time step (in days) and return the steps per day.

    Raises:
        ValueError: If ``dt`` is not in the interval (0, 1].
    """
    try:
        value = float(dt)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"dt must be a number, got {dt!r}") from exc
    if not math.isfinite(value) or value <= 0 or value > 1:
        raise ValueError(f"dt must lie in (0, 1] days, got {dt!r}")
    return max(1, int(round(1.0 / value)))


def check_population(total: float, *compartments: float,
                     tol: float = 1e-6) -> None:
    """Ensure the initial compartments add up to the total population.

    Raises:
        ValueError: If the compartments do not sum to ``total``.
    """
    summed = float(sum(compartments))
    if abs(summed - total) > tol * max(1.0, abs(total)):
        raise ValueError(
            f"initial compartments sum to {summed}, but population N={total}"
        )


def rk4_integrate(rhs: Callable[[float, np.ndarray], np.ndarray], y0,
                  days: int, dt: float) -> np.ndarray:
    """Integrate an ODE system with fixed-step RK4 and sample once per day.

    Args:
        rhs: Right-hand side ``f(t, y)`` returning a numpy array.
        y0: Initial state.
        days: Number of simulated days.
        dt: Step size in days (must be in (0, 1]).

    Returns:
        Array of shape ``(days + 1, len(y0))``; row ``k`` is the state at
        day ``k``. Values are clipped at zero (non-negative compartments).

    Raises:
        RuntimeError: If the solution becomes non-finite.
    """
    n_days = validate_days(days)
    steps = validate_dt(dt)
    h = 1.0 / steps
    y = np.array(y0, dtype=float)
    out = np.empty((n_days + 1, y.size), dtype=float)
    out[0] = y
    t = 0.0
    for day in range(n_days):
        for _ in range(steps):
            k1 = rhs(t, y)
            k2 = rhs(t + 0.5 * h, y + 0.5 * h * k1)
            k3 = rhs(t + 0.5 * h, y + 0.5 * h * k2)
            k4 = rhs(t + h, y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
            t += h
        if not np.all(np.isfinite(y)):
            raise RuntimeError(
                f"numerical instability: non-finite state on day {day + 1}"
            )
        out[day + 1] = y
    return out
