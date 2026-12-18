"""Parameter, population-consistency and result validation helpers shared by all modules."""
from __future__ import annotations

import logging
import math

import numpy as np

logger = logging.getLogger(__name__)

# Relative tolerance used when checking that compartments add up to the population.
CONSERVATION_TOLERANCE = 1e-6


def merge_config(defaults, config=None):
    """Return a new dict where values in ``config`` override ``defaults``.

    ``config=None`` returns a copy of the defaults. Anything that is not a dict
    raises ValueError so that callers can report a clean parameter error.
    """
    if config is None:
        return dict(defaults)
    if not isinstance(config, dict):
        raise ValueError(f"config must be a dict or None, got {type(config).__name__}")
    merged = dict(defaults)
    merged.update(config)
    return merged


def to_float(name, value):
    """Convert ``value`` to a finite float or raise ValueError mentioning ``name``."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"parameter '{name}' must be numeric, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"parameter '{name}' must be finite, got {value!r}")
    return number


def require_positive(name, value):
    """Return ``value`` as float after checking it is strictly positive."""
    number = to_float(name, value)
    if number <= 0:
        raise ValueError(f"parameter '{name}' must be > 0, got {number}")
    return number


def require_nonnegative(name, value):
    """Return ``value`` as float after checking it is >= 0."""
    number = to_float(name, value)
    if number < 0:
        raise ValueError(f"parameter '{name}' must be >= 0, got {number}")
    return number


def require_days(days):
    """Validate a simulation length in whole days (>= 1) and return it as int."""
    number = to_float("days", days)
    if number < 1 or not float(number).is_integer():
        raise ValueError(f"parameter 'days' must be a positive integer, got {days}")
    return int(number)


def require_dt(dt):
    """Validate the integration step (fraction of a day, in (0, 1])."""
    number = to_float("dt", dt)
    if not 0.0 < number <= 1.0:
        raise ValueError(f"parameter 'dt' must lie in (0, 1] days, got {dt}")
    return number


def check_population_sum(compartments, total, label="model"):
    """Check initial compartments are non-negative and sum to the population ``total``."""
    total = require_positive("N", total)
    values = {name: require_nonnegative(name, value) for name, value in compartments.items()}
    summed = sum(values.values())
    if abs(summed - total) > CONSERVATION_TOLERANCE * total:
        raise ValueError(
            f"{label}: initial compartments sum to {summed}, expected population N={total}"
        )
    return True


def check_result_consistency(result, keys, total, label="result"):
    """Verify that the compartments listed in ``keys`` add up to ``total`` at every day.

    Returns True when consistent, otherwise logs a warning and returns False.
    """
    arrays = [np.asarray(result[key], dtype=float) for key in keys]
    if not all(np.all(np.isfinite(a)) for a in arrays):
        logger.error("%s: non-finite values detected", label)
        return False
    totals = np.sum(arrays, axis=0)
    deviation = float(np.max(np.abs(totals - total)))
    tolerance = max(CONSERVATION_TOLERANCE * total, 1e-6)
    if deviation > tolerance:
        logger.warning("%s: compartments deviate from N by up to %.6g", label, deviation)
        return False
    logger.info("%s: compartment consistency check passed", label)
    return True
