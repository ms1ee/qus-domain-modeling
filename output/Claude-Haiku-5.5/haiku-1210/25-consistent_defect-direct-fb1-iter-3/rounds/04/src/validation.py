"""Parameter validation helpers shared by all epidemic models."""

import math
import numbers


def is_finite_number(value):
    """Return True if value is a real, finite, non-boolean number."""
    return (
        isinstance(value, numbers.Real)
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def check_rate(name, value, allow_zero=True, upper=None):
    """Check that a rate-like parameter is finite, non-negative and in range.

    Returns a list of human-readable error strings (empty if valid).
    """
    if not is_finite_number(value):
        return [f"{name} must be a finite number (got {value!r})"]
    errors = []
    if value < 0:
        errors.append(f"{name} must be non-negative (got {value})")
    elif value == 0 and not allow_zero:
        errors.append(f"{name} must be positive (got 0)")
    if upper is not None and value > upper:
        errors.append(f"{name} must not exceed {upper} (got {value})")
    return errors


def check_population(N, initial):
    """Check the total population and the initial compartment values.

    Args:
        N: total population.
        initial: dict mapping compartment names (e.g. "S0") to initial counts.
    """
    errors = []
    if not is_finite_number(N) or N <= 0:
        errors.append(f"total population N must be a positive number (got {N})")
    for name, value in initial.items():
        if not is_finite_number(value):
            errors.append(f"initial condition {name} must be a finite number (got {value!r})")
        elif value < 0:
            errors.append(f"initial condition {name} must be non-negative (got {value})")
    all_numeric = all(is_finite_number(v) for v in initial.values())
    if all_numeric and is_finite_number(N) and N > 0:
        total = sum(float(v) for v in initial.values())
        if abs(total - N) > 1e-6 * max(1.0, float(N)):
            errors.append(
                f"initial compartments sum to {total:g} but total population N={N:g}"
            )
    return errors


def _is_whole_number(value):
    """Return True for integers and integer-valued finite floats (not booleans)."""
    if isinstance(value, bool):
        return False
    if isinstance(value, numbers.Integral):
        return True
    return (
        isinstance(value, numbers.Real)
        and math.isfinite(float(value))
        and float(value).is_integer()
    )


def check_time(days, dt):
    """Check the simulation length (days) and time step (dt in (0, 1])."""
    errors = []
    if not _is_whole_number(days) or days <= 0:
        errors.append(f"simulation days must be a positive integer (got {days!r})")
    if not is_finite_number(dt) or dt <= 0 or dt > 1:
        errors.append(f"time step dt must satisfy 0 < dt <= 1 (got {dt!r})")
    return errors


def raise_on_errors(model_name, errors):
    """Raise ValueError listing all collected parameter errors."""
    if errors:
        raise ValueError(f"Invalid {model_name} parameters: " + "; ".join(errors))
