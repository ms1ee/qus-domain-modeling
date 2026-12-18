"""Input validation, result consistency checks and abnormal-data handling."""

import math

import numpy as np

# Relative tolerance used for population-balance (conservation) checks.
CONSISTENCY_RTOL = 1e-6


def check_finite_number(name, value):
    """Convert value to float and make sure it is finite."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number, got {value!r}")
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def check_nonnegative(name, value):
    """Require value >= 0."""
    number = check_finite_number(name, value)
    if number < 0:
        raise ValueError(f"{name} must be >= 0, got {number}")
    return number


def check_positive(name, value):
    """Require value > 0."""
    number = check_finite_number(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be > 0, got {number}")
    return number


def check_probability(name, value):
    """Require 0 <= value <= 1."""
    number = check_finite_number(name, value)
    if not 0.0 <= number <= 1.0:
        raise ValueError(f"{name} must lie in [0, 1], got {number}")
    return number


def check_positive_int(name, value):
    """Require a positive integer (integer-valued floats are accepted)."""
    number = check_finite_number(name, value)
    if not number.is_integer() or number < 1:
        raise ValueError(f"{name} must be a positive integer, got {value!r}")
    return int(number)


def check_compartment_total(total, values):
    """Check that initial compartment counts add up to the population size.

    Args:
        total: total population N.
        values: dict mapping compartment name to its initial count.
    """
    total = check_positive("N", total)
    s = sum(float(v) for v in values.values())
    if not math.isclose(s, total, rel_tol=1e-9, abs_tol=1e-6):
        raise ValueError(
            f"initial compartments sum to {s}, but N={total}"
        )


def check_consistency(total, series):
    """Verify that the compartments sum to the population at every time point.

    Args:
        total: total population N.
        series: dict mapping compartment name to a 1-D array.

    Returns:
        The maximum absolute deviation from N.
    """
    arrays = [np.asarray(v, dtype=float) for v in series.values()]
    if not arrays:
        return 0.0
    lengths = {a.shape for a in arrays}
    if len(lengths) != 1:
        raise ValueError("compartment arrays have inconsistent shapes")
    if any(not np.all(np.isfinite(a)) for a in arrays):
        raise ValueError("simulation produced non-finite values")
    deviation = float(np.max(np.abs(np.sum(arrays, axis=0) - total)))
    if deviation > CONSISTENCY_RTOL * total:
        raise ValueError(
            f"population balance violated: max deviation {deviation:.3g}"
        )
    return deviation


def interpolate_missing(values):
    """Fill NaN/inf entries by linear interpolation (abnormal data handling)."""
    arr = np.asarray(values, dtype=float).copy()
    mask = np.isfinite(arr)
    if not mask.any():
        raise ValueError("series contains no valid values")
    if not mask.all():
        idx = np.arange(arr.size)
        arr[~mask] = np.interp(idx[~mask], idx[mask], arr[mask])
    return arr
