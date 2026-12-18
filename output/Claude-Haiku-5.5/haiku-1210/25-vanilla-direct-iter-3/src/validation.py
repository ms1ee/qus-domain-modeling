"""Shared parameter, configuration and consistency validation helpers.

Every validator raises ``ValueError`` with a specific, human readable message
when a problem is detected, so that callers can report it directly.
"""

import copy
import math
import numbers

import numpy as np

MAX_POPULATION = 1e10
MAX_RATE = 100.0
INITIAL_TOLERANCE = 1e-6


def is_real_number(value):
    """Return True for int/float (including numpy scalars) but not for bool."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def check_finite(name, value):
    """Ensure ``value`` is a finite real number and return it as float."""
    if not is_real_number(value):
        raise ValueError(
            f"Parameter '{name}' must be a real number, got {value!r} "
            f"({type(value).__name__})"
        )
    fval = float(value)
    if not math.isfinite(fval):
        raise ValueError(f"Parameter '{name}' must be a finite number, got {fval}")
    return fval


def check_non_negative(name, value, upper=None):
    """Ensure a finite value >= 0 (and optionally <= upper)."""
    fval = check_finite(name, value)
    if fval < 0:
        raise ValueError(f"Parameter '{name}' must not be negative, got {fval}")
    if upper is not None and fval > upper:
        raise ValueError(f"Parameter '{name}'={fval} is out of range [0, {upper}]")
    return fval


def check_positive(name, value, upper=None):
    """Ensure a finite value > 0 (and optionally <= upper)."""
    fval = check_finite(name, value)
    if fval <= 0:
        raise ValueError(f"Parameter '{name}' must be positive, got {fval}")
    if upper is not None and fval > upper:
        raise ValueError(f"Parameter '{name}'={fval} is out of range (0, {upper}]")
    return fval


def check_probability(name, value):
    """Ensure a finite value in [0, 1]."""
    fval = check_finite(name, value)
    if not 0.0 <= fval <= 1.0:
        raise ValueError(f"Parameter '{name}'={fval} is out of range [0, 1]")
    return fval


def check_population(N):
    """Validate the total population size."""
    fval = check_positive("N", N)
    if fval < 1:
        raise ValueError(f"Population N={fval} must be at least 1")
    if fval > MAX_POPULATION:
        raise ValueError(
            f"Population N={fval:g} is abnormal: it exceeds the limit {MAX_POPULATION:g}"
        )
    return fval


def check_initial_conditions(N, compartments):
    """Check that all initial compartment values are >= 0 and sum to N.

    ``compartments`` maps a readable name (e.g. "S0") to its initial value.
    """
    total = 0.0
    for name, value in compartments.items():
        total += check_non_negative(name, value)
    if abs(total - N) > INITIAL_TOLERANCE * max(1.0, N):
        parts = ", ".join(f"{k}={float(v):g}" for k, v in compartments.items())
        raise ValueError(
            f"Abnormal initial conditions: {parts} sum to {total:g}, "
            f"but the population is N={N:g}"
        )
    return total


def check_time_parameters(days, dt):
    """Validate the simulation length (integer days) and the time step (0, 1]."""
    if not is_real_number(days) or not float(days).is_integer() or float(days) < 1:
        raise ValueError(f"Time parameter 'days' must be a positive integer, got {days!r}")
    fdt = check_finite("dt", dt)
    if fdt <= 0:
        raise ValueError(f"Time parameter 'dt' must be positive, got {fdt}")
    if fdt > 1:
        raise ValueError(f"Time parameter 'dt'={fdt} is out of range (0, 1] days")
    return int(days), fdt


def merge_config(defaults, config):
    """Return a deep copy of ``defaults`` updated with the user ``config``."""
    if config is None:
        return copy.deepcopy(defaults)
    if not isinstance(config, dict):
        raise ValueError(f"config must be a dictionary or None, got {type(config).__name__}")
    merged = copy.deepcopy(defaults)
    merged.update(config)
    return merged


def check_conservation(compartment_sum, N, tol=1e-6):
    """Result consistency check: compartments must add up to N.

    Returns ``(ok, max_deviation)``.
    """
    max_dev = float(np.max(np.abs(np.asarray(compartment_sum, dtype=float) - N)))
    return max_dev <= tol * max(1.0, N), max_dev
