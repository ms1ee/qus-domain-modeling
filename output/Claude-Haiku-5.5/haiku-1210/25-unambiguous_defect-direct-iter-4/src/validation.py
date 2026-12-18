"""Input, parameter and result validation helpers."""

import math

import numpy as np
import pandas as pd

REQUIRED_COLUMNS = (
    "date",
    "cumulative_confirmed",
    "cumulative_deaths",
    "cumulative_recovered",
)


def require_finite(name, value):
    """Return ``value`` as float, raising ValueError if it is not a finite number."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {number}")
    return number


def require_nonnegative(name, value):
    """Return ``value`` as float, requiring it to be >= 0."""
    number = require_finite(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {number}")
    return number


def require_positive(name, value):
    """Return ``value`` as float, requiring it to be > 0."""
    number = require_finite(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {number}")
    return number


def require_probability(name, value):
    """Return ``value`` as float, requiring it to lie in [0, 1]."""
    number = require_nonnegative(name, value)
    if number > 1:
        raise ValueError(f"{name} must not exceed 1, got {number}")
    return number


def require_int(name, value, minimum=0):
    """Return ``value`` as int, requiring an integer >= ``minimum``."""
    number = require_finite(name, value)
    if number != int(number) or int(number) < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}, got {value}")
    return int(number)


def require_positive_int(name, value):
    """Return ``value`` as a positive int."""
    return require_int(name, value, minimum=1)


def require_population_split(total, compartments):
    """Check that non-negative compartments do not exceed the total population."""
    total = require_positive("N", total)
    values = {key: require_nonnegative(key, val) for key, val in compartments.items()}
    assigned = sum(values.values())
    if assigned > total * (1.0 + 1e-9):
        raise ValueError(
            f"initial compartments sum to {assigned}, which exceeds N={total}"
        )
    return values


def check_series_consistency(series, total, tolerance=1e-6):
    """Return a list of issues found in simulated or derived compartment series."""
    issues = []
    arrays = {key: np.asarray(val, dtype=float) for key, val in series.items()}
    if not arrays:
        return ["no series supplied"]
    stacked = sum(arrays.values())
    bad = np.where(np.abs(stacked - total) > tolerance * max(total, 1.0))[0]
    if bad.size:
        issues.append(
            f"compartments do not sum to N at {bad.size} time points "
            f"(first at index {bad[0]})"
        )
    for key, arr in arrays.items():
        if not np.all(np.isfinite(arr)):
            issues.append(f"non-finite values in {key}")
        elif np.any(arr < -tolerance):
            issues.append(f"negative values in {key}")
    return issues


def check_data_integrity(df):
    """Return a list of integrity problems found in the cleaned raw data table."""
    if df is None:
        return ["no data loaded"]
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        return [f"missing columns: {missing}"]
    issues = []
    n_missing = int(df.isna().sum().sum())
    if n_missing:
        issues.append(f"{n_missing} missing values present")
    for col in REQUIRED_COLUMNS[1:]:
        values = pd.to_numeric(df[col], errors="coerce")
        if (values < 0).any():
            issues.append(f"negative values in {col}")
        if (values.diff().dropna() < 0).any():
            issues.append(f"{col} is not monotonically non-decreasing")
    if not df["date"].is_monotonic_increasing:
        issues.append("dates are not sorted in ascending order")
    if df["date"].duplicated().any():
        issues.append("duplicate dates found")
    return issues
