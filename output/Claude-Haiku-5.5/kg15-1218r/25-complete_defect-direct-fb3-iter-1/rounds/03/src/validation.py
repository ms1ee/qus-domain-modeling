"""Input integrity, parameter validity and result consistency checks."""

import math

import numpy as np

_NUMERIC_TYPES = (int, float, np.integer, np.floating)


def _is_finite_number(value):
    """Return True if value is a finite real number (booleans are rejected)."""
    if isinstance(value, bool) or not isinstance(value, _NUMERIC_TYPES):
        return False
    return math.isfinite(float(value))


def _as_integer(value):
    """Return value as a Python int if it is integral (int, numpy int or integral float)."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)) and math.isfinite(float(value)) \
            and float(value).is_integer():
        return int(value)
    return None


def check_positive(name, value):
    """Validate a strictly positive finite number and return it as float."""
    if not _is_finite_number(value) or value <= 0:
        raise ValueError(f"{name} must be a positive finite number, got {value!r}")
    return float(value)


def check_nonnegative(name, value):
    """Validate a non-negative finite number and return it as float."""
    if not _is_finite_number(value) or value < 0:
        raise ValueError(f"{name} must be a non-negative finite number, got {value!r}")
    return float(value)


def check_probability(name, value):
    """Validate a number in the closed interval [0, 1]."""
    if not _is_finite_number(value) or not 0.0 <= float(value) <= 1.0:
        raise ValueError(f"{name} must lie in [0, 1], got {value!r}")
    return float(value)


def check_positive_int(name, value):
    """Validate a strictly positive integer (integral floats accepted) and return int."""
    number = _as_integer(value)
    if number is None or number <= 0:
        raise ValueError(f"{name} must be a positive integer, got {value!r}")
    return number


def check_nonnegative_int(name, value):
    """Validate a non-negative integer (integral floats accepted) and return int."""
    number = _as_integer(value)
    if number is None or number < 0:
        raise ValueError(f"{name} must be a non-negative integer, got {value!r}")
    return number


def check_population_balance(population, values, tol=1e-6):
    """Ensure initial compartment values sum to the total population."""
    total = float(sum(values.values()))
    if abs(total - population) > tol * max(1.0, population):
        raise ValueError(
            f"initial compartments sum to {total:g}, expected population N={population:g}"
        )
    return total


def check_result_consistency(result, population, rel_tol=1e-3):
    """Return a list of issue descriptions for a model result dictionary.

    Checks finiteness, non-negativity and conservation of the total population.
    An empty list means the result is consistent.
    """
    issues = []
    keys = [k for k in ("S", "E", "I", "Sq", "Eq", "H", "R") if k in result]
    if not keys:
        return ["result contains no compartments"]
    arrays = [np.asarray(result[k], dtype=float) for k in keys]
    if len({arr.shape for arr in arrays}) != 1:
        return ["compartments have different lengths"]
    stacked = np.vstack(arrays)
    if not np.all(np.isfinite(stacked)):
        issues.append("non-finite values present")
        return issues
    if stacked.min() < -rel_tol * population:
        issues.append(f"negative compartment values (min {stacked.min():.4g})")
    max_dev = float(np.max(np.abs(stacked.sum(axis=0) - population)))
    if max_dev > rel_tol * population:
        issues.append(f"population not conserved (max deviation {max_dev:.4g})")
    return issues
