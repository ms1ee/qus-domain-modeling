"""Parameter validation helpers shared by the deterministic epidemic models."""

import logging
import math
import numbers

import numpy as np

logger = logging.getLogger(__name__)

MAX_RATE = 100.0  # upper plausibility bound for per-day rates


def is_real_number(value):
    """True for finite real numbers (bool is rejected)."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        return False
    return math.isfinite(float(value))


def _is_whole_number(value):
    """True for integers and for floats with an integral value (e.g. 100.0)."""
    if isinstance(value, bool):
        return False
    if isinstance(value, numbers.Integral):
        return True
    return is_real_number(value) and float(value).is_integer()


def check_time_parameters(days, dt):
    """Return error messages for invalid time parameters."""
    errors = []
    if not _is_whole_number(days):
        errors.append(f"Incorrect time parameter: days must be an integer, got {days!r}")
    elif days <= 0:
        errors.append(f"Incorrect time parameter: days must be positive, got {days}")
    if not is_real_number(dt):
        errors.append(f"Incorrect time parameter: dt must be a finite number, got {dt!r}")
    elif not (0 < dt <= 1):
        errors.append(f"Incorrect time parameter: dt must satisfy 0 < dt <= 1, got {dt}")
    return errors


def check_model_config(cfg, rate_keys, init_keys):
    """
    Generic validation for compartment models.

    Detects: abnormal population, negative/non-numeric rates, out-of-range rates,
    negative or non-numeric initial conditions, inconsistent initial totals,
    and incorrect time parameters. Returns a list of error messages.
    """
    errors = []
    population = cfg.get("N")
    population_ok = is_real_number(population)
    if not population_ok:
        errors.append(f"Abnormal population: N must be a finite number, got {population!r}")
    elif population <= 0:
        errors.append(f"Abnormal population: N must be positive, got {population}")

    for key in rate_keys:
        value = cfg.get(key)
        if not is_real_number(value):
            errors.append(f"Invalid parameter: {key} must be a finite number, got {value!r}")
        elif value < 0:
            errors.append(f"Negative parameter: {key} must be non-negative, got {value}")
        elif value > MAX_RATE:
            errors.append(
                f"Out-of-range parameter: {key}={value} exceeds the plausible maximum {MAX_RATE}")

    initial_values = {}
    for key in init_keys:
        value = cfg.get(key)
        if not is_real_number(value):
            errors.append(f"Abnormal initial condition: {key} must be a finite number, got {value!r}")
        elif value < 0:
            errors.append(f"Abnormal initial condition: {key} must be non-negative, got {value}")
        else:
            initial_values[key] = float(value)

    if population_ok and population > 0 and len(initial_values) == len(init_keys):
        total = sum(initial_values.values())
        if abs(total - population) > 1e-6 * max(1.0, population):
            errors.append(
                f"Abnormal initial conditions: sum of {', '.join(init_keys)} = {total} "
                f"must equal N = {population}")

    errors.extend(check_time_parameters(cfg.get("days"), cfg.get("dt")))
    return errors


def check_sir_config(cfg):
    """Validate SIR configuration; returns list of messages."""
    return check_model_config(cfg, ("beta", "gamma"), ("S0", "I0", "R0"))


def reproduction_number(numerator, denominator):
    """
    Safe ratio used for basic reproduction numbers.

    gamma = 0 (no recovery) gives infinity for a positive numerator and NaN when
    the numerator is also zero, instead of raising ZeroDivisionError.
    """
    if denominator == 0:
        if numerator > 0:
            logger.warning("Denominator is zero: basic reproduction number is infinite")
            return float("inf")
        logger.warning("Numerator and denominator are zero: reproduction number undefined")
        return float("nan")
    return float(numerator) / float(denominator)


def finite_or_none(value):
    """Return value as float if finite, else None (for JSON-friendly output)."""
    value = float(value)
    return value if np.isfinite(value) else None
