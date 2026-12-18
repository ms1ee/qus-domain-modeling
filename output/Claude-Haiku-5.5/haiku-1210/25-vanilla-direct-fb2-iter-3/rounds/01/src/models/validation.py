"""Shared parameter validation helpers for every epidemic model.

The check helpers append human-readable messages to an ``errors`` list so
that all anomalies of one configuration are reported together.
"""
import math
from numbers import Real


def is_valid_number(value):
    """Return True for finite real numbers (booleans are rejected)."""
    return (isinstance(value, Real) and not isinstance(value, bool)
            and math.isfinite(float(value)))


def check_nonnegative(errors, name, value):
    """Record an error if value is not a finite non-negative number."""
    if not is_valid_number(value):
        errors.append(f"{name} must be a finite number, got {value!r}")
        return False
    if value < 0:
        errors.append(f"{name} must be non-negative, got {value} (negative value)")
        return False
    return True


def check_positive(errors, name, value):
    """Record an error if value is not a finite strictly positive number."""
    if not is_valid_number(value):
        errors.append(f"{name} must be a finite number, got {value!r}")
        return False
    if value <= 0:
        errors.append(f"{name} must be positive, got {value}")
        return False
    return True


def check_time_parameters(errors, days, dt):
    """Check the simulation length (positive integer days) and step dt in (0, 1]."""
    ok = True
    if not is_valid_number(days) or days <= 0 or float(days) != int(float(days)):
        errors.append(f"incorrect time parameter: days must be a positive integer, got {days!r}")
        ok = False
    if not is_valid_number(dt) or not (0 < dt <= 1):
        errors.append(f"incorrect time parameter: dt must lie in (0, 1] days, got {dt!r}")
        ok = False
    return ok


def check_population(errors, N, initial):
    """Check the total population N and the initial compartment values.

    ``initial`` maps compartment names to their initial counts. Each count must
    be non-negative and the counts must sum to N (closed population).
    """
    ok = check_positive(errors, "population N", N)
    for name, value in initial.items():
        ok = check_nonnegative(errors, name, value) and ok
    if not ok:
        return False
    total = sum(float(v) for v in initial.values())
    if abs(total - float(N)) > 1e-6 * max(1.0, float(N)):
        parts = " + ".join(f"{k}={v}" for k, v in initial.items())
        errors.append(f"abnormal initial conditions: {parts} = {total:g}, "
                      f"which must equal N={N}")
        return False
    return True


def resolve_susceptible(N, S0, *others):
    """Return S0 if given, otherwise N minus the other initial compartments."""
    if S0 is not None:
        return S0
    if is_valid_number(N) and all(is_valid_number(v) for v in others):
        return N - sum(others)
    return None


def raise_if_errors(errors):
    """Raise a ValueError listing all collected parameter errors."""
    if errors:
        raise ValueError("Invalid model parameters: " + "; ".join(errors))
