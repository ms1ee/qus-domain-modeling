"""Shared parameter validation helpers and the numerical integrator used by the models."""

import math

import numpy as np

TOLERANCE = 1e-9


def check_nonnegative(name, value):
    """Return ``value`` as float after checking it is finite and non-negative.

    Raises
    ------
    ValueError
        If the value is not numeric, not finite, or negative.
    """
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a real number, got {value!r}") from None
    if math.isnan(number) or math.isinf(number):
        raise ValueError(f"{name} must be a finite number, got {value}")
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {number}")
    return number


def check_positive(name, value):
    """Return ``value`` as float after checking it is finite and strictly positive."""
    number = check_nonnegative(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {number}")
    return number


def check_days(days):
    """Validate the simulation length and return it as an int.

    Raises
    ------
    ValueError
        If ``days`` is not a positive integer.
    """
    if isinstance(days, bool):
        raise ValueError(f"days must be a positive integer, got {days!r}")
    try:
        number = float(days)
    except (TypeError, ValueError):
        raise ValueError(f"days must be a positive integer, got {days!r}") from None
    if not math.isfinite(number) or not number.is_integer() or number <= 0:
        raise ValueError(f"days must be a positive integer, got {days}")
    return int(number)


def check_dt(dt):
    """Validate the time step (in days). It must lie in (0, 1] and 1/dt must be an integer."""
    number = check_positive("dt", dt)
    if number > 1.0 + TOLERANCE:
        raise ValueError(f"dt must lie in (0, 1] days, got {number}")
    steps = 1.0 / number
    if abs(steps - round(steps)) > 1e-6:
        raise ValueError(
            f"1/dt must be an integer number of steps per day, got dt={number}"
        )
    return number


def check_population(population, compartments):
    """Validate the total population and the initial compartment values.

    Parameters
    ----------
    population : float
        Total population N (must be positive).
    compartments : dict
        Mapping of initial compartment names to counts (must be non-negative and
        sum to at most N).

    Returns
    -------
    tuple(float, dict)
        The validated population and a dict of validated initial values.
    """
    total_population = check_positive("N (total population)", population)
    values = {
        name: check_nonnegative(f"initial {name}", value)
        for name, value in compartments.items()
    }
    total = sum(values.values())
    if total > total_population + TOLERANCE:
        raise ValueError(
            f"initial compartments sum to {total:g}, which exceeds the total "
            f"population N={total_population:g}"
        )
    return total_population, values


def steps_per_day(dt):
    """Number of integrator sub-steps per day for a validated time step ``dt``."""
    return max(1, int(round(1.0 / check_dt(dt))))


def integrate_rk4(derivative, initial_state, days, dt):
    """Integrate an ODE system with classical RK4 and record one row per day.

    Parameters
    ----------
    derivative : callable
        Function ``f(y) -> dy/dt`` returning a numpy array.
    initial_state : sequence of float
        Initial state vector at day 0.
    days : int
        Number of simulated days.
    dt : float
        Sub-step size in days (1/dt must be an integer).

    Returns
    -------
    numpy.ndarray
        Array of shape (days + 1, len(initial_state)).
    """
    steps = steps_per_day(dt)
    h = 1.0 / steps
    state = np.asarray(initial_state, dtype=float).copy()
    history = np.zeros((days + 1, state.size))
    history[0] = state
    for day in range(1, days + 1):
        for _ in range(steps):
            k1 = derivative(state)
            k2 = derivative(state + 0.5 * h * k1)
            k3 = derivative(state + 0.5 * h * k2)
            k4 = derivative(state + h * k3)
            state = state + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            # Compartment counts can never be negative.
            state = np.maximum(state, 0.0)
        if not np.all(np.isfinite(state)):
            raise RuntimeError(
                f"numerical instability detected on day {day}; try a smaller dt"
            )
        history[day] = state
    return history


def basic_reproduction_number(transmission, removal):
    """Return transmission/removal, handling a zero removal rate safely.

    A zero removal rate gives an infinite R0 when transmission is positive
    (no recovery means unbounded spread); with zero transmission R0 is 0.
    """
    if removal == 0:
        return 0.0 if transmission == 0 else float("inf")
    return transmission / removal
