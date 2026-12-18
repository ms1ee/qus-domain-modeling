"""Shared parameter and data validation helpers.

Every check returns a list of human-readable error strings; an empty list means
the value is acceptable.  ``raise_if_errors`` turns such a list into a single
``ValueError`` whose message names every problem found.
"""

import math
from numbers import Real


def is_real(value):
    """Return True when ``value`` is a finite real number (booleans excluded)."""
    if isinstance(value, bool) or not isinstance(value, Real):
        return False
    return math.isfinite(float(value))


def check_nonnegative(name, value):
    """Detect non-numeric and negative values."""
    if not is_real(value):
        return [f"non-numeric value for {name}: {value!r}"]
    if value < 0:
        return [f"negative value for {name}: {value} (must be >= 0)"]
    return []


def check_positive(name, value):
    """Detect non-numeric and non-positive values."""
    if not is_real(value):
        return [f"non-numeric value for {name}: {value!r}"]
    if value <= 0:
        return [f"invalid value for {name}: {value} (must be > 0)"]
    return []


def check_range(name, value, low, high):
    """Detect out-of-range parameters."""
    if not is_real(value):
        return [f"non-numeric value for {name}: {value!r}"]
    if not low <= value <= high:
        return [f"out-of-range parameter {name}={value} (expected {low} <= {name} <= {high})"]
    return []


def check_timing(days, dt):
    """Detect incorrect time parameters (days, dt and their relation)."""
    errors = []
    if not is_real(days) or days <= 0:
        errors.append(f"incorrect time parameter: days must be a positive number, got {days!r}")
    if not is_real(dt) or dt <= 0:
        errors.append(f"incorrect time parameter: dt must be a positive number, got {dt!r}")
    if errors:
        return errors
    if dt > days:
        return [f"incorrect time parameter: dt={dt} is larger than days={days}"]
    if days / dt > 1_000_000:
        return [f"incorrect time parameter: days/dt = {days / dt:.0f} steps is too large"]
    return []


def check_population(total, compartments):
    """Check population size, non-negative compartments and their sum.

    Parameters
    ----------
    total : float
        Total population N.
    compartments : dict
        Mapping of compartment name to initial count.
    """
    errors = check_positive("N", total)
    if errors:
        return errors
    for name, value in compartments.items():
        errors.extend(check_nonnegative(name, value))
    if errors:
        return errors
    comp_sum = sum(compartments.values())
    if abs(comp_sum - total) > 1e-6 * max(1.0, float(total)):
        errors.append(
            f"abnormal initial conditions: compartments sum to {comp_sum:g} but N={total:g}"
        )
    return errors


def raise_if_errors(errors, context="model"):
    """Raise ValueError listing all collected errors, if any."""
    if errors:
        raise ValueError(f"Invalid {context} parameters: " + "; ".join(errors))
