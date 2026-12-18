"""Shared parameter validation utilities used by every model in the package.

Each check appends a descriptive message to an ``errors`` list instead of
raising immediately, so that all anomalies of one configuration are reported
together.
"""

import math
import numbers


def is_finite_number(value):
    """Return True if ``value`` is a real, finite, non-boolean number."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        return False
    return math.isfinite(float(value))


def check_finite(name, value, errors):
    """Record an error when ``value`` is not a finite number."""
    if is_finite_number(value):
        return True
    errors.append(f"{name} must be a finite number, got {value!r}")
    return False


def check_non_negative(name, value, errors):
    """Record an error when ``value`` is missing, non-numeric or negative."""
    if not check_finite(name, value, errors):
        return False
    if value < 0:
        errors.append(f"{name} must be non-negative, got {value}")
        return False
    return True


def check_positive(name, value, errors):
    """Record an error when ``value`` is not strictly positive."""
    if not check_finite(name, value, errors):
        return False
    if value <= 0:
        errors.append(f"{name} must be positive, got {value}")
        return False
    return True


def check_range(name, value, low, high, errors):
    """Record an error when ``value`` lies outside [low, high]."""
    if not check_finite(name, value, errors):
        return False
    if not (low <= value <= high):
        errors.append(f"{name} must be within [{low}, {high}], got {value}")
        return False
    return True


def check_time_settings(days, dt, errors):
    """Validate the simulation length and the step size.

    ``days`` must be a positive integer. ``dt`` must be 1/n for a positive
    integer n (for example 1, 0.5 or 0.1) so that daily samples are exact.
    """
    days_ok = check_finite("days", days, errors)
    if days_ok and (days <= 0 or float(days) != int(days)):
        errors.append(f"days must be a positive integer, got {days}")
        days_ok = False

    dt_ok = check_finite("dt", dt, errors)
    if dt_ok:
        if dt <= 0:
            errors.append(f"dt must be positive, got {dt}")
            dt_ok = False
        else:
            inverse = 1.0 / dt
            if dt > 1 or abs(inverse - round(inverse)) > 1e-9:
                errors.append("dt must equal 1/n for a positive integer n "
                              f"(e.g. 1, 0.5, 0.1), got {dt}")
                dt_ok = False
    return days_ok and dt_ok


def check_population(total, compartments, errors):
    """Validate the population size and the initial compartment values.

    Every initial compartment must be non-negative and finite, and their sum
    must equal the total population ``total``.
    """
    total_ok = check_positive("N", total, errors)
    values_ok = True
    for name, value in compartments.items():
        if not check_non_negative(name, value, errors):
            values_ok = False
    if total_ok and values_ok:
        current = sum(compartments.values())
        if abs(current - total) > 1e-6 * max(1.0, float(total)):
            names = " + ".join(compartments.keys())
            errors.append(f"abnormal initial conditions: {names} = {current} "
                          f"but N = {total}")
            return False
    return total_ok and values_ok


def merge_config(defaults, config):
    """Return a new dict with ``defaults`` overridden by ``config``."""
    if config is None:
        return dict(defaults)
    if not isinstance(config, dict):
        raise ValueError("config must be a dict, got "
                         f"{type(config).__name__}")
    merged = dict(defaults)
    merged.update(config)
    return merged


def raise_on_errors(model_name, errors):
    """Raise ValueError listing all parameter errors, if there are any."""
    if errors:
        details = "; ".join(errors)
        raise ValueError(f"{model_name} parameter error: {details}")
