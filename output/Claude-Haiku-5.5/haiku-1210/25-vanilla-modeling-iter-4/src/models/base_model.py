"""Shared base class, configuration merging and numerical integration helpers."""

import numpy as np

from models.validation import is_real_number


class Model:
    """Base class holding the attributes common to all simulation models."""

    def __init__(self, name, population_size, simulation_days, time_step=1.0):
        self.name = name
        self.population_size = population_size
        self.simulation_days = simulation_days
        self.time_step = time_step


def merge_config(defaults, config):
    """Return a new dict with default values overridden by the user configuration.

    Raises ValueError when the configuration is not a dictionary.
    """
    if config is None:
        return dict(defaults)
    if not isinstance(config, dict):
        raise ValueError(f"configuration must be a dict, got {type(config).__name__}")
    merged = dict(defaults)
    merged.update(config)
    return merged


def default_susceptible(population, *others):
    """Return population minus the other compartments, or None if inputs are invalid."""
    values = (population,) + tuple(others)
    if not all(is_real_number(v) for v in values):
        return None
    return population - sum(others)


def steps_per_day(dt):
    """Return how many integration sub-steps are taken per simulated day."""
    return max(1, int(round(1.0 / float(dt))))


def rk4_integrate(rhs, y0, days, dt):
    """Integrate dy/dt = rhs(y) with the classical fourth-order Runge-Kutta method.

    The state is sampled once per simulated day.  The returned array has shape
    (days + 1, len(y0)); row d holds the state at the end of day d.  Small negative
    values caused by round-off are clipped to zero.
    """
    spd = steps_per_day(dt)
    h = 1.0 / spd
    y = np.asarray(y0, dtype=float).copy()
    days = int(days)
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(spd):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        out[day] = y
    return out
