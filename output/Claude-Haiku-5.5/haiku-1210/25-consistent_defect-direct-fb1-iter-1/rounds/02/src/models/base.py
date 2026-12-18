"""Shared numerical integration and parameter validation helpers.

All deterministic models use :func:`integrate` (classical fourth-order
Runge-Kutta) so that the numerical scheme is identical across models.
Validation helpers return lists of human-readable error strings; models
raise a single ``ValueError`` that joins them.
"""

import math
import numbers

import numpy as np


def is_number(value):
    """Return True if ``value`` is a real number (booleans are rejected)."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def is_integer_value(value):
    """Return True if ``value`` is a finite number with an integral value."""
    return is_number(value) and math.isfinite(value) and float(value).is_integer()


def validate_population(N):
    """Check that the total population is a positive finite number."""
    if not is_number(N):
        return ["abnormal population value: N must be a number, got {!r}".format(N)]
    if not math.isfinite(N) or N <= 0:
        return ["abnormal population value: N must be a positive finite number, "
                "got {}".format(N)]
    return []


def validate_rate(name, value, upper=None):
    """Check a rate parameter: numeric, finite, non-negative and below ``upper``."""
    if not is_number(value):
        return ["invalid type: {} must be a number, got {!r}".format(name, value)]
    if not math.isfinite(value):
        return ["invalid value: {} must be finite, got {}".format(name, value)]
    if value < 0:
        return ["negative parameter: {} must be non-negative, got {}".format(name, value)]
    if upper is not None and value > upper:
        return ["out-of-range parameter: {}={} exceeds the upper bound {}".format(
            name, value, upper)]
    return []


def validate_time(days, dt):
    """Check the simulation length (positive integer days) and step size (0 < dt <= 1)."""
    errors = []
    if not is_integer_value(days) or days < 1:
        errors.append("incorrect time parameter: days must be a positive integer, "
                      "got {!r}".format(days))
    if (not is_number(dt) or not math.isfinite(dt) or dt <= 0 or dt > 1):
        errors.append("incorrect time parameter: dt must satisfy 0 < dt <= 1, "
                      "got {!r}".format(dt))
    return errors


def validate_initial(N, values):
    """Check initial compartment values: numeric, non-negative and summing to N."""
    errors = []
    for name, value in values.items():
        if not is_number(value):
            errors.append("invalid type: initial condition {} must be a number, "
                          "got {!r}".format(name, value))
        elif not math.isfinite(value):
            errors.append("invalid value: initial condition {} must be finite".format(name))
        elif value < 0:
            errors.append("abnormal initial condition: {} must be non-negative, "
                          "got {}".format(name, value))
    if errors or not is_number(N):
        return errors
    total = float(sum(values.values()))
    if abs(total - N) > 1e-6 * max(1.0, abs(N)):
        errors.append("abnormal initial condition: {} sum to {} but N = {}".format(
            " + ".join(values.keys()), total, N))
    return errors


def raise_on_errors(errors):
    """Raise ``ValueError`` with all collected messages, if there are any."""
    if errors:
        raise ValueError("Invalid model parameters: " + "; ".join(errors))


def steps_per_day(dt):
    """Number of integration sub-steps per day for a step size ``dt``."""
    return max(1, int(round(1.0 / float(dt))))


def integrate(deriv, y0, days, dt):
    """Integrate ``dy/dt = deriv(y)`` with RK4 and sample once per day.

    Parameters
    ----------
    deriv : callable
        Maps a state vector (numpy array) to its time derivative.
    y0 : sequence of float
        Initial state at day 0.
    days : int
        Number of simulated days.
    dt : float
        Step size in days (0 < dt <= 1); the day is split into round(1/dt) sub-steps.

    Returns
    -------
    numpy.ndarray
        Array of shape (days + 1, len(y0)); row k is the state at day k.
    """
    days = int(days)
    substeps = steps_per_day(dt)
    h = 1.0 / substeps
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(substeps):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        out[day] = y
    return out
