"""Input data integrity, parameter validity and result consistency checks."""

import logging
import math

import numpy as np
import pandas as pd

LOGGER = logging.getLogger(__name__)


def check_raw_data_integrity(df, required=("date", "cumulative_confirmed")):
    """Return a list of human-readable integrity issues for the raw table."""
    issues = []
    if df is None:
        return ["raw data is None"]
    if df.empty:
        return ["raw data table is empty"]
    for col in required:
        if col not in df.columns:
            issues.append(f"missing required column '{col}'")
    for col in ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered"):
        if col not in df.columns:
            continue
        values = pd.to_numeric(df[col], errors="coerce")
        n_bad = int(values.isna().sum())
        if n_bad:
            issues.append(f"{col}: {n_bad} missing or non-numeric values")
        if (values < 0).any():
            issues.append(f"{col}: negative values present")
        if values.dropna().diff().dropna().lt(0).any():
            issues.append(f"{col}: cumulative series decreases at some dates")
    if "date" in df.columns:
        dates = pd.to_datetime(df["date"], errors="coerce")
        n_bad = int(dates.isna().sum())
        if n_bad:
            issues.append(f"date: {n_bad} unparseable dates")
        if dates.dropna().duplicated().any():
            issues.append("date: duplicated dates present")
    return issues


def validate_parameters(params, positive=(), nonnegative=(), bounds=None):
    """Raise ValueError if parameters violate sign or range constraints."""
    for name in positive:
        value = params.get(name)
        if value is None or not _is_finite_number(value) or value <= 0:
            raise ValueError(f"parameter '{name}' must be a positive number, got {value}")
    for name in nonnegative:
        value = params.get(name)
        if value is None or not _is_finite_number(value) or value < 0:
            raise ValueError(f"parameter '{name}' must be non-negative, got {value}")
    for name, (low, high) in (bounds or {}).items():
        value = params.get(name)
        if value is None or not _is_finite_number(value) or not (low <= value <= high):
            raise ValueError(f"parameter '{name}' must lie in [{low}, {high}], got {value}")
    return True


def _is_finite_number(value):
    """True if value is a finite real number (bools excluded)."""
    if isinstance(value, bool):
        return False
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def check_result_consistency(result, population, keys=("S", "E", "I", "R"), rel_tol=1e-3):
    """Check finiteness, non-negativity and that compartments sum to N."""
    issues = []
    arrays = []
    for key in keys:
        if key not in result:
            issues.append(f"missing result key '{key}'")
            continue
        arr = np.asarray(result[key], dtype=float)
        if not np.all(np.isfinite(arr)):
            issues.append(f"'{key}' contains non-finite values")
        if np.any(arr < -1e-9 * population):
            issues.append(f"'{key}' contains negative values")
        arrays.append(arr)
    if arrays and population > 0:
        total = np.sum(arrays, axis=0)
        deviation = float(np.max(np.abs(total - population)) / population)
        if deviation > rel_tol:
            issues.append(f"compartment sum deviates from N by {deviation:.3e} (relative)")
    return issues


def clean_series(values, name="series"):
    """Replace non-finite entries by interpolation and clip negatives to zero.

    Returns (cleaned_array, number_of_entries_fixed).
    """
    arr = np.asarray(values, dtype=float).copy()
    if arr.ndim != 1:
        raise ValueError(f"{name} must be one-dimensional")
    bad = ~np.isfinite(arr)
    fixed = int(bad.sum())
    if fixed and fixed < arr.size:
        idx = np.arange(arr.size)
        arr[bad] = np.interp(idx[bad], idx[~bad], arr[~bad])
    elif fixed:
        arr[bad] = 0.0
    negatives = arr < 0
    fixed += int(negatives.sum())
    arr[negatives] = 0.0
    if fixed:
        LOGGER.warning("%s: %d abnormal entries repaired", name, fixed)
    return arr, fixed
