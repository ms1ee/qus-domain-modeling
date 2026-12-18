"""Shared base class and helper functions for the epidemic models."""

import numpy as np


def merge_config(defaults, config):
    """Return a new dictionary with ``defaults`` overridden by ``config``.

    Args:
        defaults: dictionary of default parameter values.
        config: user dictionary or None (None means "use the defaults").

    Raises:
        ValueError: if config is neither None nor a dictionary.
    """
    if config is None:
        return dict(defaults)
    if not isinstance(config, dict):
        raise ValueError(
            f"config must be a dict or None, got {type(config).__name__}"
        )
    merged = dict(defaults)
    merged.update(config)
    return merged


class Model:
    """Base class holding the simulation horizon and an RK4 integrator."""

    def __init__(self, name, simulation_days, time_step):
        self.name = name
        self.simulation_days = simulation_days
        self.time_step = time_step
        self.last_run_time = 0.0

    @staticmethod
    def integrate_daily(rhs, y0, days, dt):
        """Integrate an ODE system with fixed-step RK4 and sample once per day.

        Args:
            rhs: function y -> dy/dt (numpy array in, numpy array out).
            y0: initial state.
            days: number of simulated days.
            dt: time step in days; the day is split into round(1/dt) sub-steps.

        Returns:
            Array of shape (days + 1, len(y0)); row k is the state on day k.
        """
        n_sub = max(1, int(round(1.0 / dt)))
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
                y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            out[day + 1] = y
        # Numerical round-off can create tiny negative counts; clip them.
        return np.maximum(out, 0.0)
