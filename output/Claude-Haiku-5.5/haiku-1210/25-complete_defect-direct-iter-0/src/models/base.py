"""Shared helpers for the epidemic models: validation and numerical integration."""

import math

import numpy as np


def merge_config(defaults, config):
    """Return a copy of ``defaults`` updated with the entries of ``config``."""
    merged = dict(defaults)
    if config is None:
        return merged
    if not isinstance(config, dict):
        raise ValueError("config must be a dictionary or None")
    merged.update(config)
    return merged


def check_number(name, value, minimum=None, strict=False, maximum=None):
    """Validate a finite real number, optionally bounded.

    Raises ValueError with a descriptive message when the check fails.
    """
    if isinstance(value, bool) or not isinstance(
        value, (int, float, np.integer, np.floating)
    ):
        raise ValueError(f"{name} must be a real number, got {value!r}")
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite, got {value}")
    if minimum is not None:
        if strict and value <= minimum:
            raise ValueError(f"{name} must be > {minimum}, got {value}")
        if not strict and value < minimum:
            raise ValueError(f"{name} must be >= {minimum}, got {value}")
    if maximum is not None and value > maximum:
        raise ValueError(f"{name} must be <= {maximum}, got {value}")
    return value


def check_days(days):
    """Validate a positive integer number of simulated days."""
    if isinstance(days, float) and days.is_integer():
        days = int(days)
    if isinstance(days, bool) or not isinstance(days, (int, np.integer)):
        raise ValueError(f"days must be an integer, got {days!r}")
    if days < 1:
        raise ValueError(f"days must be >= 1, got {days}")
    return int(days)


def steps_per_day(dt):
    """Return the number of integration steps per day; 1/dt must be an integer."""
    ratio = 1.0 / dt
    steps = int(round(ratio))
    if steps < 1 or abs(ratio - steps) > 1e-8:
        raise ValueError(f"dt={dt} must give an integer number of steps per day")
    return steps


def check_dt(dt):
    """Validate the integration step length in days (0 < dt <= 1, 1/dt integer)."""
    dt = check_number("dt", dt, minimum=0, strict=True, maximum=1.0)
    steps_per_day(dt)
    return dt


def check_population(population, compartments, exact=False):
    """Check that initial compartments are non-negative and consistent with N.

    If ``exact`` is True the sum must equal N; otherwise it must not exceed N.
    """
    for name, value in compartments.items():
        if value < 0:
            raise ValueError(f"initial value {name} must be non-negative, got {value}")
    total = float(sum(compartments.values()))
    tol = 1e-6 * population
    if exact and abs(total - population) > tol:
        raise ValueError(
            f"initial compartments sum to {total}, but N={population}"
        )
    if not exact and total > population + tol:
        raise ValueError(
            f"initial compartments sum to {total}, exceeding N={population}"
        )


def rk4_step(rhs, y, h):
    """One classical fourth-order Runge-Kutta step for dy/dt = rhs(y)."""
    k1 = rhs(y)
    k2 = rhs(y + 0.5 * h * k1)
    k3 = rhs(y + 0.5 * h * k2)
    k4 = rhs(y + h * k3)
    return y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)


def integrate_daily(rhs, y0, days, dt):
    """Integrate an ODE system and return the state at every integer day.

    Returns an array of shape (days + 1, n_states). States are clipped at zero
    to keep compartments non-negative during numerical integration.
    """
    substeps = steps_per_day(dt)
    h = float(dt)
    y = np.array(y0, dtype=float)
    traj = np.empty((days + 1, y.size), dtype=float)
    traj[0] = y
    for day in range(1, days + 1):
        for _ in range(substeps):
            y = rk4_step(rhs, y, h)
            y = np.clip(y, 0.0, None)
        traj[day] = y
    return traj
