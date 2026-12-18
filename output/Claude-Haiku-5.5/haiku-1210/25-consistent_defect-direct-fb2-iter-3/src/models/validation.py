"""Parameter and input validation helpers shared by all models.

Each check raises ``ValueError`` with a specific message so that abnormal
inputs are reported clearly instead of crashing with numerical errors such as
division by zero.
"""

import math
import numbers


def to_finite_float(name, value):
    """Return ``value`` as a finite float, or raise ValueError."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError(f"Parameter '{name}' must be a real number, got {value!r}")
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"Parameter '{name}' must be finite, got {value}")
    return value


def check_non_negative(name, value):
    """Reject negative values (e.g. a negative transmission rate)."""
    value = to_finite_float(name, value)
    if value < 0:
        raise ValueError(
            f"Parameter '{name}' must be non-negative: a negative value ({value}) is not allowed"
        )
    return value


def check_positive(name, value):
    """Reject zero or negative values."""
    value = to_finite_float(name, value)
    if value <= 0:
        raise ValueError(f"Invalid value for '{name}': {value} (must be > 0)")
    return value


def check_range(name, value, low, high):
    """Reject values outside the closed interval [low, high]."""
    value = to_finite_float(name, value)
    if not low <= value <= high:
        raise ValueError(f"Parameter '{name}' out of range [{low}, {high}]: got {value}")
    return value


def check_positive_int(name, value):
    """Accept only positive integral values and return them as int."""
    value_f = to_finite_float(name, value)
    if value_f <= 0 or value_f != int(value_f):
        raise ValueError(f"Invalid '{name}': must be a positive integer, got {value}")
    return int(value_f)


def check_non_negative_int(name, value):
    """Accept only non-negative integral values and return them as int."""
    value_f = to_finite_float(name, value)
    if value_f < 0 or value_f != int(value_f):
        raise ValueError(f"Invalid '{name}': must be a non-negative integer, got {value}")
    return int(value_f)


def check_population(value):
    """Check that the total population is a positive number."""
    population = to_finite_float("N", value)
    if population <= 0:
        raise ValueError(f"Abnormal population value N={population}: must be positive")
    return population


def check_time_parameters(days, dt):
    """Validate the simulation length (days) and the time step (dt, in days).

    ``days`` must be a positive integer and ``dt`` must lie in (0, 1] with 1/dt
    an integer, so that every simulated day is covered by whole steps.
    """
    try:
        days_i = check_positive_int("days", days)
    except ValueError as exc:
        raise ValueError(f"Incorrect time parameter: {exc}") from None
    dt_f = to_finite_float("dt", dt)
    if not 0.0 < dt_f <= 1.0:
        raise ValueError(f"Incorrect time parameter 'dt': must lie in (0, 1] days, got {dt_f}")
    steps = 1.0 / dt_f
    if abs(steps - round(steps)) > 1e-9:
        raise ValueError(f"Incorrect time parameter 'dt': 1/dt must be an integer, got dt={dt_f}")
    return days_i, dt_f


def check_initial_conditions(N, initial):
    """Check that every compartment is non-negative, <= N, and that they sum to N.

    Parameters
    ----------
    N : float
        Total population.
    initial : dict
        Mapping from compartment name (e.g. "S0") to its initial value.
    """
    total = 0.0
    for name, raw in initial.items():
        value = to_finite_float(name, raw)
        if value < 0:
            raise ValueError(
                f"Abnormal initial condition '{name}': negative value {value} is not allowed"
            )
        if value > N:
            raise ValueError(f"Abnormal initial condition '{name}': {value} exceeds N={N}")
        total += value
    if abs(total - N) > 1e-9 * max(N, 1.0):
        parts = " + ".join(f"{k}={v}" for k, v in initial.items())
        raise ValueError(
            f"Abnormal initial conditions: {parts} sums to {total}, but must equal N={N}"
        )
