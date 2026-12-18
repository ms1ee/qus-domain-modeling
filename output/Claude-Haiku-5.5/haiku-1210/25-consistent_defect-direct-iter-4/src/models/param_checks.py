"""Parameter validation helpers shared by the epidemic models.

Every helper raises ValueError with a message that names the offending
parameter and its value, so that user errors are reported clearly.
"""

import math


def to_float(name, value):
    """Convert ``value`` to a finite float or raise ValueError."""
    if isinstance(value, bool):
        raise ValueError(f"Invalid {name}={value!r}: must be a numeric value, not a boolean")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"Invalid {name}={value!r}: must be a numeric value") from None
    if not math.isfinite(number):
        raise ValueError(f"Invalid {name}={value!r}: must be a finite number")
    return number


def require_positive(name, value):
    """Value must be strictly greater than zero (e.g. population N)."""
    number = to_float(name, value)
    if number <= 0:
        raise ValueError(f"Invalid {name}={number:g}: must be greater than 0")
    return number


def require_non_negative(name, value):
    """Value must be >= 0 (e.g. rates and initial counts)."""
    number = to_float(name, value)
    if number < 0:
        raise ValueError(f"Negative value for {name}={number:g}: must be >= 0")
    return number


def require_in_range(name, value, low, high):
    """Value must lie in the closed interval [low, high]."""
    number = to_float(name, value)
    if not low <= number <= high:
        raise ValueError(f"Out-of-range parameter {name}={number:g}: must lie in [{low:g}, {high:g}]")
    return number


def check_population(N, compartments):
    """Check that the initial compartments are non-negative and sum to N.

    ``compartments`` maps names (e.g. "S0", "I0") to initial counts.
    Returns the validated population as a float.
    """
    population = require_positive("population N", N)
    total = 0.0
    for name, value in compartments.items():
        number = to_float(name, value)
        if number < 0:
            raise ValueError(f"Abnormal initial condition {name}={number:g}: must be non-negative")
        total += number
    if not math.isclose(total, population, rel_tol=1e-9, abs_tol=1e-6):
        names = " + ".join(compartments)
        raise ValueError(f"Abnormal initial conditions: {names} = {total:g} does not equal "
                         f"population N={population:g}")
    return population


def check_time_parameters(days, dt):
    """Validate the simulation horizon and time step.

    Returns (days as int, dt as float).
    """
    days_value = to_float("time parameter days", days)
    if days_value <= 0 or not days_value.is_integer():
        raise ValueError(f"Incorrect time parameter days={days}: must be a positive integer number of days")
    dt_value = to_float("time step dt", dt)
    if dt_value <= 0:
        raise ValueError(f"Incorrect time parameter dt={dt}: must be greater than 0")
    if dt_value > days_value:
        raise ValueError(f"Incorrect time parameter dt={dt}: must not exceed days={int(days_value)}")
    return int(days_value), dt_value
