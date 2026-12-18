"""Shared helpers for the epidemic models.

Provides configuration merging, a classical fourth-order Runge-Kutta
integrator and parameter validation routines. Validation problems are
reported by raising ValueError with descriptive messages that use the
anomaly categories named in the PRD (negative values, out-of-range
parameters, abnormal initial conditions, incorrect time parameters,
abnormal population values).
"""

import math
from numbers import Real

import numpy as np


def merge_config(defaults, user_config):
    """Return a new configuration dict: ``defaults`` overridden by ``user_config``.

    Raises ValueError when ``user_config`` is neither None nor a dict.
    """
    if user_config is None:
        return dict(defaults)
    if not isinstance(user_config, dict):
        raise ValueError(
            f"invalid configuration: expected a dict, got {type(user_config).__name__}"
        )
    merged = dict(defaults)
    merged.update(user_config)
    return merged


def is_number(value):
    """Return True for finite real numbers (booleans are rejected)."""
    if isinstance(value, bool) or not isinstance(value, Real):
        return False
    return math.isfinite(float(value))


def default_susceptible(total, others):
    """Return ``total - sum(others)`` when every input is a valid number, else None."""
    if is_number(total) and all(is_number(v) for v in others):
        return total - sum(others)
    return None


def validate_population(N):
    """Check that the total population is a positive finite number."""
    errors = []
    if not is_number(N):
        errors.append(f"abnormal population value: N must be a finite number, got {N!r}")
    elif N <= 0:
        errors.append(f"abnormal population value: N must be positive, got {N}")
    return errors


def validate_time_parameters(days, dt):
    """Check the simulation length (days) and step size (dt).

    days must be a positive integer, dt a positive number not larger than days,
    and days must be an integer multiple of dt so that every integer day is
    exactly one integration step boundary.
    """
    errors = []
    if not is_number(days) or days <= 0:
        errors.append(f"incorrect time parameter: days must be a positive number, got {days!r}")
    elif float(days) != math.floor(days):
        errors.append(f"incorrect time parameter: days must be an integer, got {days}")
    if not is_number(dt) or dt <= 0:
        errors.append(f"incorrect time parameter: dt must be a positive number, got {dt!r}")
    if is_number(days) and is_number(dt) and days > 0 and dt > 0:
        if dt > days:
            errors.append(f"incorrect time parameter: dt ({dt}) must not exceed days ({days})")
        else:
            ratio = float(days) / float(dt)
            if abs(ratio - round(ratio)) > 1e-9:
                errors.append(
                    f"incorrect time parameter: dt ({dt}) must divide days ({days}) exactly"
                )
    return errors


def validate_rates(rates, upper_bounds=None):
    """Check that rates are finite, non-negative and below optional upper bounds."""
    upper_bounds = upper_bounds or {}
    errors = []
    for name, value in rates.items():
        if not is_number(value):
            errors.append(f"invalid parameter value: {name} must be a finite number, got {value!r}")
        elif value < 0:
            errors.append(f"negative value for {name}={value}: negative values are not allowed, "
                          f"must be >= 0")
        elif name in upper_bounds and value > upper_bounds[name]:
            errors.append(
                f"out-of-range parameter: {name}={value} is out of range "
                f"(upper bound {upper_bounds[name]})"
            )
    return errors


def validate_initial_conditions(N, states):
    """Check initial compartment values: finite, non-negative and summing to N."""
    errors = []
    for name, value in states.items():
        if not is_number(value):
            errors.append(f"abnormal initial condition: {name} must be a finite number, got {value!r}")
        elif value < 0:
            errors.append(f"abnormal initial condition: {name}={value} must be >= 0 (negative)")
    if errors or not is_number(N):
        return errors
    total = sum(states.values())
    if abs(total - N) > 1e-6 * max(1.0, abs(N)):
        names = ", ".join(states.keys())
        errors.append(
            f"abnormal initial condition: sum of {names} = {total} must equal N = {N}"
        )
    return errors


def raise_on_errors(errors):
    """Raise ValueError listing every collected validation error."""
    if errors:
        raise ValueError("Invalid model parameters: " + "; ".join(errors))


def rk4_integrate(deriv, y0, days, dt, max_step=None):
    """Integrate dy/dt = deriv(y) with the classical RK4 scheme.

    Returns an array of shape (days + 1, n) holding the state at each
    integer day from day 0 to day ``days``. If ``max_step`` is given, each
    step of length dt is split into enough substeps that no substep exceeds
    max_step, which keeps RK4 stable for fast rates. Tiny negative values
    caused by round-off are clipped to zero because all compartments are
    non-negative.
    """
    y = np.asarray(y0, dtype=float).copy()
    h = float(dt)
    steps = max(int(round(days / h)), 1)
    substeps = 1
    if max_step is not None and max_step > 0:
        substeps = max(1, int(math.ceil(h / float(max_step))))
    hs = h / substeps
    trajectory = np.empty((steps + 1, y.size))
    trajectory[0] = y
    for k in range(steps):
        for _ in range(substeps):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * hs * k1)
            k3 = deriv(y + 0.5 * hs * k2)
            k4 = deriv(y + hs * k3)
            y = y + (hs / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        trajectory[k + 1] = y
    indices = np.clip(np.round(np.arange(int(days) + 1) / h).astype(int), 0, steps)
    return trajectory[indices]
