"""Data validation: input integrity, parameter validity, result consistency and cleaning."""

import math
from collections.abc import Mapping

import numpy as np
import pandas as pd

COMPARTMENT_KEYS = ("S", "E", "I", "Sq", "Eq", "H", "R")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")


def clean_cumulative_series(series):
    """Coerce a cumulative count series to floats, fill gaps, clip negatives and enforce monotonicity."""
    values = pd.to_numeric(series, errors="coerce").astype(float)
    values = values.interpolate(limit_direction="both").fillna(0.0)
    values = values.clip(lower=0.0)
    return values.cummax()


def check_raw_table(table):
    """Return a list of human-readable integrity problems in the standardised raw table."""
    issues = []
    if table is None or table.empty:
        return ["raw table is empty"]
    if table["date"].isna().any():
        issues.append("raw table contains missing dates")
    if table["date"].duplicated().any():
        issues.append("raw table contains duplicated dates")
    for field in NUMERIC_FIELDS:
        column = table[field]
        missing = int(column.isna().sum())
        if missing:
            issues.append(f"{field} has {missing} missing or non-numeric values")
        if (column < 0).any():
            issues.append(f"{field} contains negative values")
        if (column.diff().dropna() < 0).any():
            issues.append(f"{field} is not monotonically non-decreasing")
    return issues


def check_parameter_values(params):
    """Return issues for parameter values that are not finite or are negative."""
    issues = []
    if not isinstance(params, Mapping):
        return ["parameters must be a mapping"]
    for name, value in params.items():
        if value is None:
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            issues.append(f"{name} is not numeric: {value!r}")
            continue
        if not math.isfinite(number):
            issues.append(f"{name} is not finite: {value!r}")
        elif number < 0:
            issues.append(f"{name} is negative: {value!r}")
    return issues


def check_compartments(compartments, population, tolerance=1e-6):
    """Check that compartment arrays are finite, non-negative and sum to the population."""
    issues = []
    arrays = {
        key: np.asarray(value, dtype=float)
        for key, value in compartments.items()
        if key in COMPARTMENT_KEYS
    }
    if not arrays:
        return ["no compartments supplied"]
    total = sum(arrays.values())
    for key, values in arrays.items():
        if not np.all(np.isfinite(values)):
            issues.append(f"{key} contains non-finite values")
        if np.any(values < -tolerance):
            issues.append(f"{key} contains negative values")
    deviation = float(np.max(np.abs(total - population)))
    if deviation > tolerance * max(float(population), 1.0):
        issues.append(f"compartments deviate from N by up to {deviation:.6g}")
    return issues


def check_result_consistency(result, population, tolerance=1e-6):
    """Consistency check for a simulation result dictionary."""
    compartments = {key: result[key] for key in COMPARTMENT_KEYS if key in result}
    return check_compartments(compartments, population, tolerance)
