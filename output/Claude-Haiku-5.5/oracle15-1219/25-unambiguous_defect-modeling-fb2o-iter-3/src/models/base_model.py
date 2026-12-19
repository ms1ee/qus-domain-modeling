"""Shared base class, parameter validation helpers and the ODE integrator."""
from __future__ import annotations

import math
from collections.abc import Callable, Mapping

import numpy as np


class EpidemicModel:
    """Base class for compartmental epidemic models.

    Holds the model name, the simulation horizon in days, the total population
    ``N`` and the integration time step ``dt`` (in days, 0 < dt <= 1).
    """

    def __init__(self, name: str, days, population, dt=1.0) -> None:
        self.name = str(name)
        self.days = validate_days(days)
        self.N = validate_positive(population, "N")
        self.dt = validate_dt(dt)
        self.steps_per_day = steps_per_day(self.dt)

    def time_axis(self) -> np.ndarray:
        """Return the day stamps 0..days as floats."""
        return np.arange(self.days + 1, dtype=float)

    def run_simulation(self) -> dict:
        """Run the simulation; implemented by subclasses."""
        raise NotImplementedError("subclasses must implement run_simulation")


def _to_float(value, name: str) -> float:
    """Convert ``value`` to a finite float or raise ValueError."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def validate_non_negative(value, name: str) -> float:
    """Return ``value`` as float if it is >= 0, otherwise raise ValueError."""
    number = _to_float(value, name)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {value!r}")
    return number


def validate_positive(value, name: str) -> float:
    """Return ``value`` as float if it is > 0, otherwise raise ValueError."""
    number = _to_float(value, name)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {value!r}")
    return number


def validate_days(days) -> int:
    """Return the simulation length as a positive integer."""
    number = _to_float(days, "days")
    if number < 1 or not number.is_integer():
        raise ValueError(f"days must be a positive integer, got {days!r}")
    return int(number)


def validate_dt(dt) -> float:
    """Return the time step, which must lie in (0, 1] days."""
    number = _to_float(dt, "dt")
    if not 0.0 < number <= 1.0:
        raise ValueError(f"dt must lie in (0, 1], got {dt!r}")
    return number


def steps_per_day(dt: float) -> int:
    """Number of integration sub-steps per simulated day."""
    return max(1, int(round(1.0 / dt)))


def merge_config(defaults: Mapping, config) -> dict:
    """Overlay a user configuration on top of a default parameter set."""
    if config is None:
        return dict(defaults)
    if not isinstance(config, Mapping):
        raise ValueError("config must be a mapping or None")
    merged = dict(defaults)
    merged.update(config)
    return merged


def resolve_susceptible(s0, population: float, others: Mapping) -> float:
    """Return the initial susceptible count and check that all compartments sum to N.

    If ``s0`` is None it is derived as ``N - sum(others)``.
    """
    others_sum = 0.0
    for name, value in others.items():
        others_sum += validate_non_negative(value, name)
    if s0 is None:
        s0 = population - others_sum
    s0 = validate_non_negative(s0, "S0")
    total = s0 + others_sum
    if not math.isclose(total, population, rel_tol=1e-9, abs_tol=1e-6):
        raise ValueError(
            f"initial compartments sum to {total}, but N = {population}")
    return s0


def integrate_ode(deriv: Callable[[np.ndarray], np.ndarray], y0, days: int,
                  dt: float = 1.0) -> np.ndarray:
    """Integrate an autonomous ODE system with classical RK4.

    Returns an array of shape (days + 1, len(y0)) holding the state at every
    integer day. Negative values produced by numerical error are clipped to 0.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.array(y0, dtype=float)
    out = np.zeros((days + 1, y.size))
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        y = np.maximum(y, 0.0)
        out[day] = y
    return out
