"""Shared helpers for the model implementations: config merging and time integration."""

import numpy as np

from validation import check_positive, check_positive_int


def merge_config(defaults, config):
    """Return a new dictionary: defaults overridden by the entries of config."""
    if config is None:
        config = {}
    if not isinstance(config, dict):
        raise ValueError("config must be a dict or None")
    merged = dict(defaults)
    merged.update(config)
    return merged


def derive_susceptible(merged, user_config, other_keys):
    """Derive S0 = N - sum(other initial compartments) when N is given without S0."""
    if "N" in user_config and "S0" not in user_config:
        merged["S0"] = merged["N"] - sum(merged[key] for key in other_keys)
    return merged


def check_days(days):
    """Validate the simulation length in days."""
    return check_positive_int("days", days)


def steps_per_day(dt):
    """Return the number of integration steps per day for a step size dt (days)."""
    dt = check_positive("dt", dt)
    if dt > 1.0:
        raise ValueError(f"dt must not exceed one day, got {dt}")
    steps = round(1.0 / dt)
    if steps < 1 or abs(1.0 / dt - steps) > 1e-9:
        raise ValueError(f"1/dt must be an integer number of steps, got dt={dt}")
    return int(steps)


def integrate_rk4(rhs, y0, days, dt):
    """Integrate dy/dt = rhs(y) with classical RK4 and record the state every day.

    Returns an array of shape (days + 1, len(y0)); row k holds the state at day k.
    Negative values produced by numerical error are clipped to zero.
    """
    steps = steps_per_day(dt)
    h = 1.0 / steps
    y = np.asarray(y0, dtype=float).copy()
    trajectory = np.empty((days + 1, y.size), dtype=float)
    trajectory[0] = y
    for day in range(1, days + 1):
        for _ in range(steps):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        trajectory[day] = y
    if not np.all(np.isfinite(trajectory)):
        raise RuntimeError("numerical integration produced non-finite values")
    return trajectory
