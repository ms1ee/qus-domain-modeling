"""Parameter validation, input integrity checks and result consistency checks."""

import math

import numpy as np

from utils import get_logger

logger = get_logger(__name__)


def to_float(name, value):
    """Convert ``value`` to a finite float or raise ValueError."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got bool")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def require_nonnegative(name, value):
    """Validate a non-negative number."""
    number = to_float(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {number}")
    return number


def require_positive(name, value):
    """Validate a strictly positive number."""
    number = to_float(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {number}")
    return number


def require_probability(name, value):
    """Validate a number in the closed interval [0, 1]."""
    number = to_float(name, value)
    if not 0.0 <= number <= 1.0:
        raise ValueError(f"{name} must lie in [0, 1], got {number}")
    return number


def validate_time_settings(days, dt):
    """Validate the simulation length (positive integer days) and step size.

    Returns the number of days as an int.  ``dt`` is the nominal step size in
    days and must lie in (0, 1].
    """
    day_value = to_float("days", days)
    if day_value < 1 or not day_value.is_integer():
        raise ValueError(f"days must be a positive integer, got {days!r}")
    step = to_float("dt", dt)
    if not 0.0 < step <= 1.0:
        raise ValueError(f"dt must lie in (0, 1] days, got {dt!r}")
    return int(day_value)


def check_total_population(total, parts):
    """Raise ValueError unless the initial compartments sum to ``total``."""
    part_sum = float(sum(parts.values()))
    if abs(part_sum - total) > 1e-6 * max(1.0, abs(total)):
        detail = ", ".join(f"{key}={value}" for key, value in parts.items())
        raise ValueError(
            f"initial compartments ({detail}) sum to {part_sum}, "
            f"but the total population is {total}"
        )


def check_nonnegative_series(name, values, tol=1e-6):
    """Return False (and log) if a series contains NaN, inf or negative values."""
    arr = np.asarray(values, dtype=float)
    if not np.all(np.isfinite(arr)):
        logger.warning("%s: non-finite values in result", name)
        return False
    if arr.size and float(arr.min()) < -tol:
        logger.warning("%s: negative values in result (min %.3g)", name, float(arr.min()))
        return False
    return True


def check_conservation(name, arrays, expected, rel_tol=1e-6):
    """Check that the compartments in ``arrays`` sum to ``expected`` at all times."""
    stacked = np.vstack([np.asarray(a, dtype=float) for a in arrays])
    deviation = float(np.max(np.abs(stacked.sum(axis=0) - expected)))
    ok = deviation <= rel_tol * max(1.0, abs(expected))
    if not ok:
        logger.warning("%s: population not conserved (max deviation %.3g)", name, deviation)
    return ok
