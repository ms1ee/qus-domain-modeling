"""Shared base class and numerical helpers for the epidemic models.

All compartment models are integrated with a classical fourth-order
Runge-Kutta scheme on a uniform grid of step ``dt``. The returned
trajectories are sampled at integer days 0..days.
"""

import numpy as np


def require_number(name, value, positive=False, nonnegative=False):
    """Convert ``value`` to float and validate it.

    Raises
    ------
    ValueError
        If the value is not numeric, not finite, or violates the sign
        requirements.
    """
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got bool {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not np.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    if positive and number <= 0:
        raise ValueError(f"{name} must be > 0, got {value!r}")
    if nonnegative and number < 0:
        raise ValueError(f"{name} must be >= 0, got {value!r}")
    return number


def merge_config(defaults, config):
    """Overlay a user configuration dictionary on top of defaults."""
    if config is None:
        return dict(defaults)
    if not isinstance(config, dict):
        raise ValueError("config must be a dict or None")
    merged = dict(defaults)
    merged.update(config)
    return merged


def check_initial_compartments(population, values, tolerance=1e-6):
    """Check that initial compartment values are non-negative and fit the population."""
    for name, value in values.items():
        if value < -tolerance:
            raise ValueError(f"initial {name} must be >= 0, got {value}")
    total = float(sum(values.values()))
    if total > population + tolerance:
        raise ValueError(
            f"initial compartments sum to {total}, exceeding total population {population}"
        )


def rk4_integrate(rhs, y0, days, dt):
    """Integrate ``dy/dt = rhs(t, y)`` with classical RK4.

    Parameters
    ----------
    rhs : callable
        Right-hand side returning an array-like of derivatives.
    y0 : array-like
        Initial state.
    days : float
        Final time (days).
    dt : float
        Nominal step size. The step is adjusted so that an integer number
        of equal steps covers ``days`` exactly.

    Returns
    -------
    numpy.ndarray
        Array of shape (days + 1, len(y0)) sampled at integer days.
    """
    y0 = np.asarray(y0, dtype=float).ravel()
    days = float(days)
    dt = float(dt)
    if days <= 0:
        raise ValueError("days must be > 0")
    if dt <= 0:
        raise ValueError("dt must be > 0")
    n_days = int(round(days))
    n_steps = max(1, int(round(days / dt)))
    h = days / n_steps
    trajectory = np.empty((n_steps + 1, y0.size))
    trajectory[0] = y0
    y = y0.copy()
    t = 0.0
    for step in range(n_steps):
        k1 = np.asarray(rhs(t, y), dtype=float)
        k2 = np.asarray(rhs(t + h / 2.0, y + h / 2.0 * k1), dtype=float)
        k3 = np.asarray(rhs(t + h / 2.0, y + h / 2.0 * k2), dtype=float)
        k4 = np.asarray(rhs(t + h, y + h * k3), dtype=float)
        y = y + h / 6.0 * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        t += h
        trajectory[step + 1] = y
    day_index = np.round(np.arange(n_days + 1) * n_steps / days).astype(int)
    return trajectory[day_index]


class EpidemicModel:
    """Base class holding the population size and the simulation horizon."""

    def __init__(self, name, total_population, simulation_days):
        population = require_number("total_population", total_population, positive=True)
        days = require_number("simulation_days", simulation_days, positive=True)
        self.name = str(name)
        self.total_population = int(round(population))
        self.simulation_days = int(round(days))

    def run_simulation(self):
        """Run the model; implemented by subclasses."""
        raise NotImplementedError("subclasses must implement run_simulation()")
