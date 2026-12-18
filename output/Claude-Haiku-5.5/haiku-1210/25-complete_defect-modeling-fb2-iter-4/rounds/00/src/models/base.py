"""Shared helpers for the epidemic models.

Provides configuration merging, parameter validation, a fixed-step
Runge-Kutta 4 integrator and a common base class.
"""

import math
from numbers import Real

import numpy as np


def merge_config(defaults, config):
    """Merge a user configuration on top of default values."""
    if config is None:
        config = {}
    if not isinstance(config, dict):
        raise ValueError("configuration must be a dict or None")
    merged = dict(defaults)
    merged.update(config)
    return merged


def _to_real(name, value):
    """Convert ``value`` to a finite float or raise ValueError."""
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a real number, got {value!r}")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def require_positive(name, value, allow_zero=False):
    """Validate that a parameter is positive (or non-negative)."""
    number = _to_real(name, value)
    if number < 0 or (number == 0 and not allow_zero):
        kind = "non-negative" if allow_zero else "positive"
        raise ValueError(f"{name} must be {kind}, got {number}")
    return number


def require_days(days):
    """Validate a positive integer number of simulation days."""
    number = _to_real("days", days)
    if number <= 0 or number != int(number):
        raise ValueError(f"days must be a positive integer, got {days!r}")
    return int(number)


def require_time_step(dt):
    """Validate the time step (in days), which must lie in (0, 1]."""
    number = _to_real("dt", dt)
    if not 0.0 < number <= 1.0:
        raise ValueError(f"dt must lie in (0, 1] days, got {number}")
    return number


def require_population_sum(population, compartments, tol=1e-6):
    """Check that the compartments add up to the total population."""
    total = sum(float(v) for v in compartments.values())
    if abs(total - population) > tol * max(population, 1.0):
        raise ValueError(
            f"compartments sum to {total}, but population N is {population}"
        )


def rk4_integrate(deriv, y0, days, dt):
    """Integrate ``dy/dt = deriv(y)`` with a fixed-step RK4 scheme.

    The effective step is ``1 / round(1 / dt)`` days. The state is recorded
    at every integer day from 0 to ``days``. Negative values produced by
    numerical error are clipped to zero.

    Returns an array of shape (days + 1, len(y0)).
    """
    y = np.asarray(y0, dtype=float).copy()
    steps = max(1, int(round(1.0 / dt)))
    h = 1.0 / steps
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(steps):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        out[day] = y
    return out


class EpidemicModel:
    """Base class holding the common simulation settings."""

    def __init__(self, name, population_size, simulation_days, time_step):
        self.name = str(name)
        self.population_size = require_positive("population_size", population_size)
        self.simulation_days = require_days(simulation_days)
        self.time_step = require_time_step(time_step)

    def time_axis(self):
        """Return the daily time points 0..simulation_days."""
        return np.arange(self.simulation_days + 1, dtype=float)

    def integrate(self, deriv, y0):
        """Integrate the model's derivative function with RK4."""
        return rk4_integrate(deriv, y0, self.simulation_days, self.time_step)
