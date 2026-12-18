"""Shared infrastructure for compartmental epidemic models."""

import math

import numpy as np

from validation import require_positive


class CompartmentalModel:
    """Base class holding the common time-stepping attributes of compartmental models."""

    def __init__(self, name, model_type, time_step_days=1.0, simulation_days=100):
        self.name = name
        self.model_type = model_type
        self.time_step_days = float(time_step_days)
        self.simulation_days = int(simulation_days)


def merge_config(defaults, config):
    """Return a new dict with ``config`` values overriding ``defaults``."""
    if config is None:
        config = {}
    if not isinstance(config, dict):
        raise ValueError(f"config must be a dict or None, got {type(config).__name__}")
    merged = dict(defaults)
    merged.update(config)
    return merged


def substeps_per_day(dt):
    """Number of RK4 sub-steps used per output day for the time step ``dt``.

    Time steps larger than one day are clipped to daily integration.
    """
    dt = require_positive("dt", dt)
    return max(1, int(math.ceil(1.0 / dt - 1e-9)))


def integrate_daily(rhs, y0, days, dt):
    """Integrate an autonomous ODE system with RK4 and return daily values.

    Args:
        rhs: callable mapping a state array to its time derivative array.
        y0: initial state.
        days: number of simulated days.
        dt: time step in days (sub-steps per day are derived from it).

    Returns:
        Array of shape (days + 1, n_compartments) with the state at day 0..days.
    """
    n_sub = substeps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.zeros((days + 1, y.size))
    out[0] = y
    for day in range(days):
        for _ in range(n_sub):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = np.maximum(y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4), 0.0)
        out[day + 1] = y
    return out
