"""Parameter validity, data integrity and result consistency checks.

All helpers raise ``ValueError`` for invalid user input so that the models
and the pipeline can report precise error messages.
"""

import logging
import math

import numpy as np

LOGGER = logging.getLogger("epidemic")


def check_number(name, value):
    """Return ``value`` as a finite float or raise ValueError."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def check_positive(name, value):
    """Return ``value`` as float, requiring it to be strictly positive."""
    number = check_number(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be > 0, got {value!r}")
    return number


def check_nonnegative(name, value):
    """Return ``value`` as float, requiring it to be >= 0."""
    number = check_number(name, value)
    if number < 0:
        raise ValueError(f"{name} must be >= 0, got {value!r}")
    return number


def check_int(name, value, minimum=0):
    """Return ``value`` as int, requiring an integer >= ``minimum``."""
    number = check_number(name, value)
    if not number.is_integer() or number < minimum:
        raise ValueError(
            f"{name} must be an integer >= {minimum}, got {value!r}")
    return int(number)


def check_days(days):
    """Return the simulation length as a positive integer."""
    return check_int("days", days, minimum=1)


def check_dt(dt):
    """Validate a per-day time step: dt in (0, 1] with 1/dt an integer."""
    step = check_positive("dt", dt)
    if step > 1.0:
        raise ValueError(f"dt must not exceed 1 day, got {dt!r}")
    inverse = 1.0 / step
    if abs(inverse - round(inverse)) > 1e-9:
        raise ValueError(f"1/dt must be an integer, got dt={dt!r}")
    return step


def check_population(total, parts, rel_tol=1e-9):
    """Check that the compartments in ``parts`` sum to ``total``."""
    total = check_positive("N", total)
    for name, value in parts.items():
        check_nonnegative(name, value)
    summed = float(sum(parts.values()))
    if abs(summed - total) > rel_tol * total + 1e-9:
        names = ", ".join(parts)
        raise ValueError(
            f"compartments ({names}) sum to {summed:g}, expected N={total:g}")


def sanitize_series(name, values):
    """Return a float array with negatives clipped to zero.

    Non-finite values are treated as a fatal data error.
    """
    arr = np.asarray(values, dtype=float)
    if not np.all(np.isfinite(arr)):
        raise RuntimeError(f"{name} contains non-finite values")
    negatives = int(np.sum(arr < 0))
    if negatives:
        LOGGER.warning("%s has %d negative values; clipped to 0",
                       name, negatives)
        arr = np.maximum(arr, 0.0)
    return arr


def check_result_consistency(result, compartments, total_population=None,
                             tol=1e-6):
    """Return a list of human-readable consistency issues (empty if OK).

    Checks: presence of compartments, equal lengths, finiteness,
    non-negativity and (optionally) population conservation.
    """
    issues = []
    lengths = set()
    for name in compartments:
        if name not in result:
            issues.append(f"missing compartment {name}")
            continue
        arr = np.asarray(result[name], dtype=float)
        lengths.add(arr.size)
        if not np.all(np.isfinite(arr)):
            issues.append(f"{name} contains non-finite values")
        elif arr.size and arr.min() < -tol:
            issues.append(f"{name} has negative values (min {arr.min():.3g})")
    if len(lengths) > 1:
        issues.append("compartment arrays have different lengths")
    if total_population is not None and not issues and lengths:
        total = sum(np.asarray(result[n], dtype=float) for n in compartments)
        deviation = float(np.max(np.abs(total - total_population)))
        if deviation > tol * max(1.0, float(total_population)):
            issues.append(
                f"population not conserved (max deviation {deviation:.3g})")
    return issues
