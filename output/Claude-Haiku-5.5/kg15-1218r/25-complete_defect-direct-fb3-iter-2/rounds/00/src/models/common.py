"""Shared helpers for the epidemic models.

Provides configuration merging, parameter validation and a fixed-step
fourth-order Runge-Kutta integrator used by the compartmental models.
"""

from collections.abc import Mapping

import numpy as np

# Compartments (other than S) whose initial counts reduce the susceptible pool.
POPULATION_KEYS = ("E0", "I0", "R0", "Sq0", "Eq0", "H0")
POPULATION_TOLERANCE = 1e-6


def merge_config(defaults, config=None):
    """Return a copy of ``defaults`` updated with the user ``config``.

    When ``S0`` is not given explicitly, it is derived as N minus the initial
    counts of all other compartments so that the initial state always sums to
    the total population.

    Raises:
        ValueError: if ``config`` is neither None nor a mapping, or if the
            compartment values are not numeric.
    """
    merged = dict(defaults)
    if config is None:
        return merged
    if not isinstance(config, Mapping):
        raise ValueError("config must be a dictionary or None")
    merged.update(config)
    if "S0" not in config and "N" in merged:
        try:
            others = sum(float(merged[key]) for key in POPULATION_KEYS if key in merged)
            merged["S0"] = float(merged["N"]) - others
        except (TypeError, ValueError) as exc:
            raise ValueError("Population compartment values must be numeric") from exc
    return merged


def get_float(config, key):
    """Fetch a finite numeric configuration value.

    Raises:
        ValueError: if the key is missing, not numeric, or not finite.
    """
    if key not in config:
        raise ValueError(f"Missing configuration key '{key}'.")
    try:
        value = float(config[key])
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"Configuration key '{key}' must be numeric, got {config[key]!r}."
        ) from exc
    if not np.isfinite(value):
        raise ValueError(f"Configuration key '{key}' must be finite.")
    return value


def check_population(total, compartments):
    """Verify that the total population is positive and the compartments sum to it.

    Raises:
        ValueError: on a non-positive population, a negative compartment, or a
            compartment sum that differs from the total population.
    """
    if not np.isfinite(total) or total <= 0:
        raise ValueError("Total population N must be a positive number.")
    for name, value in compartments.items():
        if value < 0:
            raise ValueError(f"Initial value {name} must be non-negative, got {value}.")
    total_compartments = float(sum(compartments.values()))
    if abs(total_compartments - total) > POPULATION_TOLERANCE * total:
        raise ValueError(
            f"Initial compartments sum to {total_compartments}, which does not "
            f"equal the total population N={total}."
        )


def check_rates(rates):
    """Verify that every rate is finite and non-negative.

    Raises:
        ValueError: if any rate is negative or not finite.
    """
    for name, value in rates.items():
        if not np.isfinite(value) or value < 0:
            raise ValueError(f"Rate {name} must be finite and non-negative, got {value}.")


def check_time(days, dt):
    """Validate the simulation horizon and step size.

    Returns:
        int: the number of simulated days.

    Raises:
        ValueError: if ``days`` is not a positive integer or ``dt`` is not in (0, 1].
    """
    if days <= 0 or not float(days).is_integer():
        raise ValueError(f"days must be a positive integer, got {days}.")
    if not 0.0 < dt <= 1.0:
        raise ValueError(f"dt must satisfy 0 < dt <= 1, got {dt}.")
    return int(days)


def rk4_integrate(deriv, y0, days, dt=1.0, nonnegative=True):
    """Integrate dy/dt = deriv(y) with the classical RK4 scheme.

    Args:
        deriv: callable mapping a state array to its time derivative array.
        y0: initial state.
        days: integration horizon in days.
        dt: step size in days (0 < dt <= 1).
        nonnegative: clip states at zero after each step (population counts).

    Returns:
        numpy.ndarray of shape (days + 1, len(y0)) sampled at integer days.

    Raises:
        ValueError: if the numerical solution becomes non-finite.
    """
    y = np.asarray(y0, dtype=float).copy()
    n_steps = int(round(days / dt))
    states = np.empty((n_steps + 1, y.size), dtype=float)
    states[0] = y
    for step in range(n_steps):
        k1 = deriv(y)
        k2 = deriv(y + 0.5 * dt * k1)
        k3 = deriv(y + 0.5 * dt * k2)
        k4 = deriv(y + dt * k3)
        y = y + dt * (k1 + 2.0 * k2 + 2.0 * k3 + k4) / 6.0
        if nonnegative:
            y = np.maximum(y, 0.0)
        if not np.all(np.isfinite(y)):
            raise ValueError("Numerical instability: non-finite state encountered.")
        states[step + 1] = y
    day_steps = np.minimum(np.rint(np.arange(days + 1) / dt).astype(int), n_steps)
    return states[day_steps]
