"""Shared numerical helpers and parameter validation used by all epidemic models."""

import math
import numbers

import numpy as np


def is_number(value):
    """Return True if value is a finite real number (booleans are rejected)."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        return False
    return math.isfinite(float(value))


def is_positive_integer(value):
    """Return True if value is a finite number equal to a positive integer."""
    return is_number(value) and float(value).is_integer() and value > 0


def check_non_negative(name, value, errors):
    """Append an error message when value is not a finite, non-negative number."""
    if not is_number(value):
        errors.append(f"invalid value: {name}={value!r} is not a finite number")
        return False
    if value < 0:
        errors.append(f"negative value: {name}={value} must be >= 0")
        return False
    return True


def check_upper_bound(name, value, upper, errors):
    """Append an error message when value exceeds the given upper bound."""
    if is_number(value) and value > upper:
        errors.append(
            f"out of range (out-of-range parameter): {name}={value} exceeds the upper bound {upper}"
        )


def check_population(total, compartments, errors):
    """Check population size N and the initial compartment values.

    Detects abnormal population values (N <= 0 or non-numeric), negative initial
    values and initial conditions whose sum differs from N.
    """
    if not is_number(total):
        errors.append(f"abnormal population: N={total!r} is not a finite number")
        return
    if total <= 0:
        errors.append(f"abnormal population: N={total} must be positive")
        return
    valid = True
    for name, value in compartments.items():
        valid = check_non_negative(name, value, errors) and valid
    if valid:
        total_initial = sum(compartments.values())
        if abs(total_initial - total) > 1e-6 * max(1.0, float(total)):
            parts = " + ".join(compartments)
            errors.append(
                f"abnormal initial conditions: {parts} = {total_initial} must equal N = {total}"
            )


def check_time_parameters(days, dt, errors):
    """Check the simulation length (days) and the time step (dt, must divide one day)."""
    if not is_positive_integer(days):
        errors.append(f"incorrect time parameter: days={days!r} must be a positive integer")
    if not is_number(dt) or dt <= 0 or dt > 1:
        errors.append(f"incorrect time parameter: dt={dt!r} must satisfy 0 < dt <= 1")
    elif abs(round(1.0 / dt) * dt - 1.0) > 1e-9:
        errors.append(f"incorrect time parameter: 1/dt must be an integer (dt={dt})")


def raise_if_errors(errors, model_name):
    """Raise ValueError with all collected messages if the list is not empty."""
    if errors:
        raise ValueError(f"{model_name} parameter error(s): " + "; ".join(errors))


def steps_per_day(dt):
    """Number of integration sub-steps per simulated day."""
    return int(round(1.0 / dt))


def rk4_integrate(deriv, y0, days, dt):
    """Integrate dy/dt = deriv(y) with fixed-step RK4 and return one row per day.

    Returns an array of shape (days + 1, len(y0)); row k is the state at day k.
    Components are clipped at zero to keep population counts non-negative.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    n_days = int(days)
    out = np.empty((n_days + 1, y.size))
    out[0] = y
    for day in range(n_days):
        for _ in range(n_sub):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = np.maximum(y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4), 0.0)
        out[day + 1] = y
    return out


def merge_config(defaults, config):
    """Return a new dict with user values overriding defaults."""
    if config is None:
        config = {}
    if not isinstance(config, dict):
        raise ValueError(f"config must be a dict or None, got {type(config).__name__}")
    merged = dict(defaults)
    merged.update(config)
    return merged


def derive_susceptible(cfg, user_config, other_keys):
    """If the user did not give S0, derive it as N minus the other initial compartments."""
    if "S0" not in user_config and is_number(cfg.get("N")):
        if all(is_number(cfg.get(key)) for key in other_keys):
            cfg["S0"] = cfg["N"] - sum(cfg[key] for key in other_keys)
    return cfg
