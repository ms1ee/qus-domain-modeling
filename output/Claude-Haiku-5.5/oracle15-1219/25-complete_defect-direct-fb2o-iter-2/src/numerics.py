"""Shared numerical utilities: parameter validation, time-grid handling and a fixed-step RK4 solver."""

import numpy as np


def normalize_time_settings(days, dt):
    """Validate the simulation length and derive the number of sub-steps per day.

    Args:
        days: simulation length in days. Positive integers (or floats with an
            integer value, e.g. read from JSON) are accepted.
        dt: requested step size in days (must be positive). The effective step used
            by the solvers is 1 / steps_per_day, which is exact for dt values that
            divide one day and the nearest valid grid otherwise.

    Returns:
        tuple[int, int]: (days, steps_per_day), with steps_per_day >= 1.

    Raises:
        ValueError: if either value is invalid.
    """
    try:
        days_value = float(days)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"days must be a positive integer, got {days!r}") from exc
    if not np.isfinite(days_value) or not days_value.is_integer() or days_value <= 0:
        raise ValueError(f"days must be a positive integer, got {days!r}")

    try:
        dt_value = float(dt)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"dt must be a positive number, got {dt!r}") from exc
    if not np.isfinite(dt_value) or dt_value <= 0:
        raise ValueError(f"dt must be a positive number, got {dt!r}")

    steps = max(1, int(round(1.0 / dt_value)))
    return int(days_value), steps


def require_number(name, value, minimum=None, strict=False):
    """Convert a parameter to float and check it is finite and above a bound.

    Args:
        name: parameter name used in error messages.
        value: the raw value.
        minimum: optional lower bound.
        strict: if True the value must be strictly greater than ``minimum``.

    Returns:
        float: the validated value.

    Raises:
        ValueError: if the value is not numeric, not finite, or out of bounds.
    """
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not np.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    if minimum is not None:
        bad = number <= minimum if strict else number < minimum
        if bad:
            operator = ">" if strict else ">="
            raise ValueError(f"{name} must be {operator} {minimum}, got {value!r}")
    return number


def rk4_integrate(derivative, y0, days, dt):
    """Integrate dy/dt = derivative(y) with a fixed-step fourth-order Runge-Kutta scheme.

    The solver takes ``steps_per_day`` equal sub-steps of length 1/steps_per_day per day,
    so the output grid is always one value per whole day.

    Args:
        derivative: callable returning the time derivative (numpy array) for state y.
        y0: initial state vector.
        days: number of days to integrate.
        dt: requested step size in days.

    Returns:
        numpy.ndarray: array of shape (days + 1, len(y0)); row k is the state at day k.

    Raises:
        FloatingPointError: if the numerical solution becomes non-finite.
    """
    days, steps = normalize_time_settings(days, dt)
    h = 1.0 / steps
    y = np.asarray(y0, dtype=float).copy()
    if y.ndim != 1:
        raise ValueError("initial state must be a one-dimensional sequence")

    out = np.zeros((days + 1, y.size))
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(steps):
            k1 = np.asarray(derivative(y), dtype=float)
            k2 = np.asarray(derivative(y + 0.5 * h * k1), dtype=float)
            k3 = np.asarray(derivative(y + 0.5 * h * k2), dtype=float)
            k4 = np.asarray(derivative(y + h * k3), dtype=float)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            # Compartment counts can never be negative; clip round-off.
            y = np.maximum(y, 0.0)
        out[day] = y

    if not np.all(np.isfinite(out)):
        raise FloatingPointError("numerical solution became non-finite; check parameters")
    return out


def peak_value_and_day(curve):
    """Return the maximum of a curve and the index (day) where it occurs."""
    arr = np.asarray(curve, dtype=float)
    index = int(np.argmax(arr))
    return float(arr[index]), index
