"""Shared base class, configuration merging and numerical integration helpers."""

from collections.abc import Mapping

import numpy as np


class Model:
    """Base class for all simulation models.

    Attributes:
        name: human readable model name.
        simulation_days: number of simulated days (results hold days + 1 points).
        time_step: integration step in days, 0 < time_step <= 1.
    """

    def __init__(self, name, simulation_days, time_step):
        try:
            days = int(simulation_days)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{name}: simulation days must be an integer") from exc
        if days <= 0:
            raise ValueError(f"{name}: simulation days must be positive, got {simulation_days}")
        try:
            dt = float(time_step)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{name}: time step must be a number") from exc
        if not 0.0 < dt <= 1.0:
            raise ValueError(f"{name}: time step must satisfy 0 < dt <= 1 day, got {time_step}")
        self.name = name
        self.simulation_days = days
        self.time_step = dt

    @property
    def steps_per_day(self):
        """Number of integration sub-steps performed per simulated day."""
        return max(1, int(round(1.0 / self.time_step)))


def merge_config(defaults, config):
    """Return a new dictionary with ``config`` values overriding ``defaults``."""
    if config is None:
        return dict(defaults)
    if not isinstance(config, Mapping):
        raise ValueError("configuration must be a mapping of parameter names to values")
    merged = dict(defaults)
    merged.update(config)
    return merged


def default_susceptible(total, *others):
    """Return total minus the other compartments, or None if not computable."""
    try:
        return float(total) - sum(float(value) for value in others)
    except (TypeError, ValueError):
        return None


def integrate_rk4(rhs, y0, days, steps_per_day):
    """Integrate an ODE system with fixed-step RK4 and record one row per day.

    Args:
        rhs: callable returning the derivative vector for a state vector.
        y0: initial state.
        days: number of simulated days.
        steps_per_day: integration sub-steps per day.

    Returns:
        Array of shape (days + 1, n_states); row d is the state at day d.
    """
    y = np.asarray(y0, dtype=float).copy()
    h = 1.0 / steps_per_day
    out = np.empty((days + 1, y.size))
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(steps_per_day):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            # Compartments are counts: clip tiny negative numerical errors.
            y = np.maximum(y, 0.0)
        out[day] = y
    return out
