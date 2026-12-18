"""Parameter validity checks, input integrity checks and result consistency checks.

Every check raises ``ValueError`` with a descriptive message on failure so that
callers can report the problem without crashing the whole program.
"""

import math

import numpy as np


def _to_float(name, value):
    """Convert ``value`` to a finite float or raise ``ValueError``."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be numeric, got bool {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be numeric, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def check_positive(name, value):
    """Return ``value`` as float if it is strictly positive."""
    number = _to_float(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be > 0, got {value!r}")
    return number


def check_non_negative(name, value):
    """Return ``value`` as float if it is zero or positive."""
    number = _to_float(name, value)
    if number < 0:
        raise ValueError(f"{name} must be >= 0, got {value!r}")
    return number


def check_time_settings(days, dt):
    """Validate the simulation length (integer days) and the time step.

    Returns
    -------
    tuple[int, float]
        Number of simulated days and the time step.
    """
    days_value = check_positive("days", days)
    if not days_value.is_integer():
        raise ValueError(f"days must be an integer, got {days!r}")
    dt_value = check_positive("dt", dt)
    return int(days_value), dt_value


def check_population_balance(total, population, tolerance=1e-6):
    """Ensure that the initial compartments add up to the total population."""
    total_value = _to_float("compartment total", total)
    population_value = _to_float("population", population)
    if abs(total_value - population_value) > tolerance * max(abs(population_value), 1.0):
        raise ValueError(
            f"initial compartments sum to {total_value}, expected population {population_value}"
        )


def check_result_consistency(result, population, keys, rel_tolerance=1e-4):
    """Check simulation output for finiteness, non-negativity and conservation.

    Returns
    -------
    list[str]
        Human-readable issues. An empty list means the result is consistent.
    """
    issues = []
    arrays = []
    scale = max(abs(float(population)), 1.0)
    for key in keys:
        if key not in result:
            issues.append(f"missing compartment {key}")
            continue
        array = np.asarray(result[key], dtype=float)
        if not np.all(np.isfinite(array)):
            issues.append(f"{key} contains non-finite values")
        if np.any(array < -rel_tolerance * scale):
            issues.append(f"{key} contains negative values")
        arrays.append(array)
    if arrays and all(a.shape == arrays[0].shape for a in arrays):
        total = np.sum(arrays, axis=0)
        if np.any(np.abs(total - population) > rel_tolerance * scale):
            issues.append("total population is not conserved")
    return issues


def check_data_integrity(frame, required_columns):
    """Return a list of integrity problems found in a pandas DataFrame."""
    issues = []
    if frame is None or len(frame) == 0:
        return ["data table is empty"]
    for column in required_columns:
        if column not in frame.columns:
            issues.append(f"missing required column '{column}'")
            continue
        missing = int(frame[column].isna().sum())
        if missing:
            issues.append(f"column '{column}' has {missing} missing values")
        numeric_values = frame[column].dropna()
        if numeric_values.dtype.kind in "if" and (numeric_values < 0).any():
            issues.append(f"column '{column}' has negative values")
    return issues
