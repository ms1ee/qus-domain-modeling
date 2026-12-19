"""Shared validation helpers, the RK4 integrator and the common model base class."""

from __future__ import annotations

from typing import Any, Callable, Mapping, Optional

import numpy as np

MAX_TIME_STEP = 1.0  # one day: the models work on daily resolution at most


def validate_positive_int(value: Any, name: str) -> int:
    """Return ``value`` as a strictly positive integer or raise ``ValueError``."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if not isinstance(value, (int, np.integer)):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if value <= 0:
        raise ValueError(f"{name} must be positive, got {value}")
    return int(value)


def _as_finite_float(value: Any, name: str) -> float:
    """Convert ``value`` to a finite float or raise ``ValueError``."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not np.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def validate_non_negative(value: Any, name: str) -> float:
    """Return ``value`` as a float >= 0 or raise ``ValueError``."""
    number = _as_finite_float(value, name)
    if number < 0:
        raise ValueError(f"{name} must be >= 0, got {value!r}")
    return number


def validate_positive(value: Any, name: str) -> float:
    """Return ``value`` as a float > 0 or raise ``ValueError``."""
    number = _as_finite_float(value, name)
    if number <= 0:
        raise ValueError(f"{name} must be > 0, got {value!r}")
    return number


def validate_time_step(dt: Any) -> float:
    """Validate the time step (in days): 0 < dt <= 1."""
    step = validate_positive(dt, "dt")
    if step > MAX_TIME_STEP:
        raise ValueError(f"dt must not exceed {MAX_TIME_STEP} day, got {dt!r}")
    return step


def merge_config(defaults: Mapping[str, Any], config: Optional[Mapping[str, Any]]) -> dict:
    """Overlay a user configuration on top of the model defaults."""
    if config is None:
        return dict(defaults)
    if not isinstance(config, Mapping):
        raise ValueError(f"config must be a mapping or None, got {type(config).__name__}")
    merged = dict(defaults)
    merged.update(config)
    return merged


def check_population_split(total: float, parts: Mapping[str, float]) -> None:
    """Ensure initial compartments are non-negative and sum to the total population."""
    for key, value in parts.items():
        if value < 0:
            raise ValueError(f"initial value {key} must be >= 0, got {value}")
    subtotal = float(sum(parts.values()))
    tolerance = max(1e-6, 1e-9 * abs(total))
    if abs(subtotal - total) > tolerance:
        raise ValueError(
            f"initial compartments sum to {subtotal}, expected total population N={total}"
        )


def rk4_integrate(
    derivative: Callable[[np.ndarray], np.ndarray],
    y0: Any,
    days: int,
    dt: float,
) -> np.ndarray:
    """Integrate an ODE system with classical RK4 and return one row per day.

    The step size is ``1 / round(1 / dt)`` days, so every day boundary is hit exactly.
    Values are clipped at zero to keep compartments non-negative.

    Returns an array of shape ``(days + 1, n_states)``.
    """
    y = np.asarray(y0, dtype=float).copy()
    if y.ndim != 1:
        raise ValueError("initial state must be a one-dimensional sequence")
    steps_per_day = max(1, int(round(1.0 / dt)))
    h = 1.0 / steps_per_day
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(steps_per_day):
            k1 = derivative(y)
            k2 = derivative(y + 0.5 * h * k1)
            k3 = derivative(y + 0.5 * h * k2)
            k4 = derivative(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        out[day] = y
    if not np.all(np.isfinite(out)):
        raise FloatingPointError("numerical integration produced non-finite values")
    return out


class EpidemicModel:
    """Base class holding attributes common to all compartmental models.

    Attributes:
        name: model name.
        N: total population.
        days: simulated number of days.
        dt: time step in days.
    """

    def __init__(self, name: str, total_population: Any, simulation_days: Any, dt: Any = 1.0):
        self.name = str(name)
        self.N = validate_positive_int(total_population, "N")
        self.days = validate_positive_int(simulation_days, "days")
        self.dt = validate_time_step(dt)
