"""Base class and shared numerical utilities for the epidemic models."""

import logging
from collections.abc import Mapping

import numpy as np

from validation import check_time_settings

logger = logging.getLogger(__name__)


def merge_config(defaults, config):
    """Return a copy of ``defaults`` updated with the user supplied ``config``.

    Raises
    ------
    ValueError
        If ``config`` is neither None nor a mapping.
    """
    merged = dict(defaults)
    if config is None:
        return merged
    if not isinstance(config, Mapping):
        raise ValueError("config must be a mapping (dict) or None")
    unknown = sorted(set(config) - set(defaults))
    if unknown:
        logger.debug("Extra configuration keys supplied: %s", unknown)
    merged.update(config)
    return merged


def integrate_rk4(derivative, initial_state, days, dt=1.0):
    """Integrate an autonomous ODE system with classic fourth-order Runge-Kutta.

    The internal step is ``1/round(1/dt)`` days so that the state is recorded
    exactly once per day.  Compartments are clipped at zero after every step to
    keep the numerical solution physically meaningful.

    Returns
    -------
    numpy.ndarray
        Array of shape ``(days + 1, n_compartments)``.
    """
    steps_per_day = max(1, int(round(1.0 / dt)))
    h = 1.0 / steps_per_day
    state = np.asarray(initial_state, dtype=float).copy()
    trajectory = np.empty((days + 1, state.size), dtype=float)
    trajectory[0] = state
    for day in range(1, days + 1):
        for _ in range(steps_per_day):
            k1 = derivative(state)
            k2 = derivative(state + 0.5 * h * k1)
            k3 = derivative(state + 0.5 * h * k2)
            k4 = derivative(state + h * k3)
            state = state + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            state = np.maximum(state, 0.0)
        trajectory[day] = state
    return trajectory


class EpidemicModel:
    """Common attributes (name, simulation length and time step) of all models."""

    def __init__(self, name, simulation_days, time_step=1.0):
        if not isinstance(name, str) or not name.strip():
            raise ValueError("model name must be a non-empty string")
        self.name = name
        self.simulation_days, self.time_step = check_time_settings(simulation_days, time_step)

    def run_simulation(self):
        """Run the simulation; implemented by subclasses."""
        raise NotImplementedError("subclasses must implement run_simulation()")
