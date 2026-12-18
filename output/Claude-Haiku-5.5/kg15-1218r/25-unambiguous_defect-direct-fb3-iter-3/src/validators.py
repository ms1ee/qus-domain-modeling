"""Input validation and result consistency checks shared by all modules."""

import logging
import math

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


def require_finite(name, value):
    """Return ``value`` as float, raising ValueError if it is not a finite number."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be numeric, got {value!r}") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def require_positive(name, value):
    """Return ``value`` as float, requiring it to be strictly positive."""
    number = require_finite(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {value!r}")
    return number


def require_non_negative(name, value):
    """Return ``value`` as float, requiring it to be zero or positive."""
    number = require_finite(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {value!r}")
    return number


def require_probability(name, value):
    """Return ``value`` as float, requiring it to lie in [0, 1]."""
    number = require_finite(name, value)
    if not 0.0 <= number <= 1.0:
        raise ValueError(f"{name} must lie in [0, 1], got {value!r}")
    return number


def require_positive_int(name, value, allow_zero=False):
    """Return ``value`` as int, requiring an integral value above zero (or zero if allowed)."""
    number = require_finite(name, value)
    if not number.is_integer():
        raise ValueError(f"{name} must be an integer, got {value!r}")
    result = int(number)
    if result < 0 or (result == 0 and not allow_zero):
        raise ValueError(f"{name} must be a positive integer, got {value!r}")
    return result


def check_time_step(dt):
    """Validate a time step; it must be positive and not exceed one day."""
    step = require_positive("dt", dt)
    if step > 1.0:
        raise ValueError(f"dt must not exceed 1 day, got {dt!r}")
    return step


def check_result_consistency(result, population, compartments=("S", "E", "I", "R"), rel_tol=1e-3):
    """Check finiteness, non-negativity and population conservation of a result.

    Returns the list of detected issues (also logged as warnings).
    """
    issues = []
    for key in compartments:
        if key not in result:
            issues.append(f"missing compartment '{key}'")
            continue
        arr = np.asarray(result[key], dtype=float)
        if not np.all(np.isfinite(arr)):
            issues.append(f"{key} contains non-finite values")
        if arr.size and arr.min() < -rel_tol * population:
            issues.append(f"{key} has negative values (min {arr.min():.4g})")
    if all(key in result for key in compartments):
        total = sum(np.asarray(result[key], dtype=float) for key in compartments)
        deviation = float(np.max(np.abs(total - population)))
        if deviation > rel_tol * population:
            issues.append(
                f"compartments do not sum to the population (max deviation {deviation:.4g})"
            )
    for issue in issues:
        logger.warning("consistency check: %s", issue)
    return issues


def check_input_integrity(df, required=("cumulative_confirmed",)):
    """Inspect a raw data table and return a list of integrity issues."""
    issues = []
    if df is None:
        return ["no data frame supplied"]
    if df.empty:
        issues.append("data frame is empty")
    for column in required:
        if column not in df.columns:
            issues.append(f"missing required column '{column}'")
    for column in ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered"):
        if column not in df.columns:
            continue
        series = pd.to_numeric(df[column], errors="coerce")
        n_missing = int(series.isna().sum())
        if n_missing:
            issues.append(f"{column}: {n_missing} missing or non-numeric values")
        n_negative = int((series < 0).sum())
        if n_negative:
            issues.append(f"{column}: {n_negative} negative values")
        valid = series.dropna()
        if len(valid) > 1 and (valid.diff().dropna() < 0).any():
            issues.append(f"{column}: cumulative series decreases")
    if "date" in df.columns and df["date"].duplicated().any():
        issues.append("date: duplicated dates present")
    for issue in issues:
        logger.warning("input integrity: %s", issue)
    return issues
