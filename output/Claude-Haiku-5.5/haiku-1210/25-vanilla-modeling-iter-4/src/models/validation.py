"""Parameter validation helpers shared by all model implementations.

Every check returns a list of human-readable error strings; an empty list means
the value is acceptable.  ``raise_on_errors`` converts a non-empty list into a
ValueError whose message lists all problems found.
"""

import numbers


def is_real_number(value):
    """Return True when value is a finite real number (booleans are rejected)."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        return False
    try:
        return bool(value == value and abs(value) != float("inf"))
    except TypeError:
        return False


def check_population(population):
    """Detect abnormal population values (non-numeric or non-positive N)."""
    if not is_real_number(population):
        return [f"abnormal population value: N must be a finite number, got {population!r}"]
    if population <= 0:
        return [f"abnormal population value: N must be positive, got {population}"]
    return []


def check_time_parameters(days, dt):
    """Detect incorrect time parameters (days and dt)."""
    errors = []
    days_ok = False
    if not is_real_number(days):
        errors.append(f"incorrect time parameter: days must be a finite number, got {days!r}")
    elif days <= 0 or days != int(days):
        errors.append(f"incorrect time parameter: days must be a positive integer, got {days}")
    else:
        days_ok = True

    dt_ok = False
    if not is_real_number(dt):
        errors.append(f"incorrect time parameter: dt must be a finite number, got {dt!r}")
    elif dt <= 0:
        errors.append(f"incorrect time parameter: dt must be positive, got {dt}")
    elif dt > 1:
        errors.append(f"incorrect time parameter: dt must not exceed 1 day, got {dt}")
    else:
        dt_ok = True

    if days_ok and dt_ok and dt > days:
        errors.append(f"incorrect time parameter: dt={dt} is larger than the simulation length {days}")
    return errors


def check_initial_conditions(population, compartments):
    """Detect abnormal initial conditions (non-numeric, negative, or not summing to N)."""
    errors = []
    for name, value in compartments.items():
        if not is_real_number(value):
            errors.append(f"abnormal initial condition: {name} must be a finite number, got {value!r}")
        elif value < 0:
            errors.append(f"abnormal initial condition: {name} must be non-negative, got {value}")
    if not errors and is_real_number(population) and population > 0:
        total = sum(compartments.values())
        if abs(total - population) > 1e-6 * population:
            names = " + ".join(compartments.keys())
            errors.append(
                f"abnormal initial condition: {names} = {total} does not equal N = {population}"
            )
    return errors


def check_rate(name, value, positive=False, hint=""):
    """Check that a rate is a finite, non-negative number (strictly positive if requested)."""
    if not is_real_number(value):
        return [f"invalid parameter {name}: must be a finite number, got {value!r}"]
    if value < 0:
        return [f"negative parameter {name}={value}: must be non-negative"]
    if positive and value == 0:
        suffix = f" ({hint})" if hint else ""
        return [f"zero parameter {name}=0: must be strictly positive{suffix}"]
    return []


def check_probability(name, value):
    """Check that a value lies in the closed interval [0, 1]."""
    if not is_real_number(value):
        return [f"invalid parameter {name}: must be a finite number, got {value!r}"]
    if value < 0 or value > 1:
        return [f"out-of-range parameter {name}={value}: must lie in [0, 1]"]
    return []


def raise_on_errors(errors):
    """Raise ValueError listing every error when the list is not empty."""
    if errors:
        raise ValueError("Invalid parameters: " + " | ".join(errors))
