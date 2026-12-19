"""Shared numerical integration and parameter validation helpers."""

import math

import numpy as np


def is_real_number(value):
    """Return True for finite, non-boolean real numbers."""
    if isinstance(value, (bool, np.bool_)):
        return False
    if not isinstance(value, (int, float, np.integer, np.floating)):
        return False
    return math.isfinite(float(value))


def collect_number(name, value, errors):
    """Validate that ``value`` is a finite number; append a message otherwise."""
    if not is_real_number(value):
        errors.append(f"{name} must be a finite number, got {value!r}")
        return None
    return float(value)


def collect_population(value, errors):
    """Validate the total population N (must be positive)."""
    n = collect_number("population N", value, errors)
    if n is not None and n <= 0:
        errors.append(f"abnormal population value: N must be positive, got {n:g}")
        return None
    return n


def collect_rate(name, value, errors):
    """Validate a non-negative rate or coefficient (zero is allowed)."""
    v = collect_number(name, value, errors)
    if v is not None and v < 0:
        errors.append(f"negative parameter: {name} must be non-negative, got {v:g}")
        return None
    return v


def collect_time(days, dt, errors):
    """Validate the simulation length (positive integer) and time step in (0, 1]."""
    days_out = None
    if is_real_number(days) and float(days) == int(float(days)) and float(days) >= 1:
        days_out = int(days)
    else:
        errors.append(f"incorrect time parameter: days must be a positive integer, got {days!r}")
    dt_out = None
    v = collect_number("time step dt", dt, errors)
    if v is not None:
        if 0.0 < v <= 1.0:
            dt_out = v
        else:
            errors.append(f"out-of-range time step: dt must lie in (0, 1], got {v:g}")
    return days_out, dt_out


def collect_initial_conditions(N, initial, errors):
    """Validate initial compartment counts and check that they sum to N.

    Args:
        N: total population (float or None when invalid).
        initial: ordered mapping of compartment name -> initial count.
        errors: list receiving error messages.

    Returns:
        dict of validated initial values (missing entries are omitted).
    """
    values = {}
    for name, value in initial.items():
        v = collect_number(f"initial condition {name}", value, errors)
        if v is None:
            continue
        if v < 0:
            errors.append(f"abnormal initial condition: {name} must be non-negative, got {v:g}")
            continue
        values[name] = v
    if N is not None and len(values) == len(initial):
        total = sum(values.values())
        if not math.isclose(total, N, rel_tol=1e-9, abs_tol=1e-6):
            parts = " + ".join(f"{k}={v:g}" for k, v in values.items())
            errors.append(
                f"abnormal initial conditions: {parts} = {total:g}, "
                f"but must equal N = {N:g}"
            )
    return values


def raise_on_errors(model_name, errors):
    """Raise ValueError listing every collected parameter problem."""
    if errors:
        raise ValueError(f"Invalid {model_name} configuration: " + "; ".join(errors))


def steps_per_day(dt):
    """Number of integration sub-steps per simulated day for a time step ``dt``."""
    return max(1, int(round(1.0 / float(dt))))


def rk4_step(func, y, h):
    """One classical fourth-order Runge-Kutta step."""
    k1 = func(y)
    k2 = func(y + 0.5 * h * k1)
    k3 = func(y + 0.5 * h * k2)
    k4 = func(y + h * k3)
    return y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)


def integrate_daily(derivatives, y0, days, dt):
    """Integrate an ODE system and sample the state once per day.

    Args:
        derivatives: callable returning the time derivative (numpy array).
        y0: initial state vector.
        days: number of simulated days.
        dt: time step in days, in (0, 1].

    Returns:
        numpy array of shape (days + 1, n_states); row k is day k.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    traj = np.zeros((days + 1, y.size))
    traj[0] = y
    for day in range(1, days + 1):
        for _ in range(n_sub):
            y = np.maximum(rk4_step(derivatives, y, h), 0.0)
        traj[day] = y
    return traj
