"""Parameter validation helpers shared by the epidemic models.

Each helper appends a human readable message to ``errors`` when a problem is
found, so that all anomalies can be reported at once.
"""

import math
import numbers


def is_real_number(value):
    """Return True for finite, non-boolean real numbers."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        return False
    return math.isfinite(float(value))


def check_population(N, errors):
    """Validate the total population N (must be a positive finite number)."""
    if not is_real_number(N):
        errors.append(f"abnormal population value: N must be a finite number, got {N!r}")
        return False
    if N <= 0:
        errors.append(f"abnormal population value: N must be positive, got {N}")
        return False
    return True


def check_rate(name, value, errors, maximum=None):
    """Validate a non-negative rate, optionally bounded above."""
    if not is_real_number(value):
        errors.append(f"{name} must be a finite number, got {value!r}")
        return False
    if value < 0:
        errors.append(f"negative parameter: {name} must be >= 0, got {value}")
        return False
    if maximum is not None and value > maximum:
        errors.append(f"out-of-range parameter: {name} must be <= {maximum}, got {value}")
        return False
    return True


def check_initial(name, value, errors):
    """Validate a non-negative initial compartment value."""
    if not is_real_number(value):
        errors.append(f"initial condition {name} must be a finite number, got {value!r}")
        return False
    if value < 0:
        errors.append(f"abnormal initial condition: {name} must be >= 0, got {value}")
        return False
    return True


def check_time(days, dt, errors):
    """Validate the simulation length (positive integer days) and time step."""
    ok = True
    if (not is_real_number(days)) or float(days) != math.floor(float(days)) or days <= 0:
        errors.append(f"incorrect time parameter: days must be a positive integer, got {days!r}")
        ok = False
    if not is_real_number(dt):
        errors.append(f"incorrect time parameter: dt must be a finite number, got {dt!r}")
        ok = False
    elif not 0 < dt <= 1:
        errors.append(f"out-of-range parameter: dt must satisfy 0 < dt <= 1 day, got {dt}")
        ok = False
    return ok


def check_totals(N, values, errors, tol=1e-6):
    """Check that the initial compartments sum to the total population."""
    total = sum(values.values())
    if abs(total - N) > tol * max(1.0, abs(N)):
        parts = " + ".join(f"{k}={v}" for k, v in values.items())
        errors.append(f"abnormal initial conditions: {parts} = {total}, but must equal N={N}")
        return False
    return True


def raise_if_errors(errors, model_name):
    """Raise ValueError listing every validation error, if any."""
    if errors:
        raise ValueError(f"Invalid {model_name} parameters: " + "; ".join(errors))
