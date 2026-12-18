"""Shared parameter validation helpers used by all model classes.

Every helper appends human-readable messages to an ``errors`` list.  Messages
are prefixed with the anomaly category (negative parameter, out-of-range
parameter, abnormal initial condition, incorrect time parameter, abnormal
population) so that failures are easy to diagnose.
"""

import math
import numbers

from models._integrator import steps_per_day


def is_real_number(value):
    """Return True for finite real numbers (booleans are rejected)."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        return False
    return math.isfinite(float(value))


def check_population(N, errors):
    """Validate the total population ``N``."""
    if not is_real_number(N):
        errors.append(f"abnormal population: N must be a finite number, got {N!r}")
    elif N <= 0:
        errors.append(f"abnormal population: N must be positive, got {N}")


def check_rate(name, value, errors, upper=None):
    """Validate a non-negative rate, optionally bounded above."""
    if not is_real_number(value):
        errors.append(f"invalid parameter: {name} must be a finite number, got {value!r}")
    elif value < 0:
        errors.append(f"negative parameter: {name} must be non-negative, got {value}")
    elif upper is not None and value > upper:
        errors.append(f"parameter out of range: {name}={value} exceeds upper bound {upper}")


def check_time(days, dt, errors):
    """Validate the simulation length (days) and step size (dt)."""
    if not is_real_number(days) or not float(days).is_integer() or days <= 0:
        errors.append(f"incorrect time parameter: days must be a positive integer, got {days!r}")
    if not is_real_number(dt):
        errors.append(f"incorrect time parameter: dt must be a finite number, got {dt!r}")
    elif not 0 < dt <= 1:
        errors.append(f"incorrect time parameter: dt must satisfy 0 < dt <= 1, got {dt}")
    else:
        try:
            steps_per_day(dt)
        except ValueError as exc:
            errors.append(f"incorrect time parameter: {exc}")


def check_initial_conditions(values, N, errors):
    """Validate initial compartment counts against the population ``N``."""
    valid = True
    for name, value in values.items():
        if not is_real_number(value):
            errors.append(f"abnormal initial condition: {name} must be a finite number, got {value!r}")
            valid = False
        elif value < 0:
            errors.append(f"negative initial condition: {name} must be non-negative, got {value}")
            valid = False
    if not valid or not is_real_number(N) or N <= 0:
        return
    for name, value in values.items():
        if value > N:
            errors.append(f"parameter out of range: {name}={value} exceeds population N={N}")
    total = float(sum(values.values()))
    if abs(total - N) > 1e-6 * max(1.0, abs(N)):
        errors.append(
            f"abnormal initial condition: compartments sum to {total}, which must equal N={N}"
        )


def derive_susceptible(cfg, user_config, others):
    """Set ``cfg['S0']`` to ``N - sum(others)`` unless the user supplied S0."""
    if user_config and user_config.get("S0") is not None:
        return
    N = cfg.get("N")
    values = [cfg.get(key) for key in others]
    if is_real_number(N) and all(is_real_number(v) for v in values):
        cfg["S0"] = N - sum(values)


def raise_if_errors(errors, model_name):
    """Raise ``ValueError`` listing all collected validation errors."""
    if errors:
        raise ValueError(f"{model_name} parameter validation failed: " + "; ".join(errors))
