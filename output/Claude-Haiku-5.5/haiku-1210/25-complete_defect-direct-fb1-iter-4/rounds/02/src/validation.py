"""Input integrity, parameter validity and result consistency checks."""
import logging
import math

import numpy as np

logger = logging.getLogger(__name__)

REQUIRED_COLUMNS = ("date", "cumulative_confirmed", "cumulative_deaths",
                    "cumulative_recovered")


def check_raw_table(table):
    """Return a list of human-readable integrity issues for the raw table."""
    issues = []
    missing = [c for c in REQUIRED_COLUMNS if c not in table.columns]
    if missing:
        issues.append("missing columns: " + ", ".join(missing))
    if len(table) < 2:
        issues.append("fewer than two records")
    for column in REQUIRED_COLUMNS[1:]:
        if column not in table.columns:
            continue
        values = table[column]
        n_missing = int(values.isna().sum())
        if n_missing:
            issues.append(f"{column}: {n_missing} missing values")
        if (values.dropna() < 0).any():
            issues.append(f"{column}: negative values")
    if "date" in table.columns and table["date"].duplicated().any():
        issues.append("duplicate dates")
    for issue in issues:
        logger.warning("data integrity: %s", issue)
    return issues


def clean_cumulative_series(values, name):
    """Handle abnormal values in a cumulative series.

    Missing values are linearly interpolated, negatives are set to zero and
    the series is forced to be non-decreasing (cumulative counts).
    """
    arr = np.array(values, dtype=float)
    if arr.size == 0:
        raise ValueError(f"{name}: empty series")
    bad = ~np.isfinite(arr)
    if bad.all():
        raise ValueError(f"{name}: no valid values")
    if bad.any():
        idx = np.arange(arr.size)
        arr[bad] = np.interp(idx[bad], idx[~bad], arr[~bad])
        logger.warning("%s: interpolated %d invalid values", name,
                       int(bad.sum()))
    if (arr < 0).any():
        logger.warning("%s: clipped negative values to zero", name)
        arr = np.maximum(arr, 0.0)
    monotone = np.maximum.accumulate(arr)
    if np.any(monotone != arr):
        logger.warning("%s: enforced non-decreasing cumulative values", name)
        arr = monotone
    return arr


def check_parameter_ranges(params, ranges):
    """Verify that each named parameter is finite and within [low, high]."""
    for name, (low, high) in ranges.items():
        if name not in params:
            raise ValueError(f"missing parameter {name}")
        value = params[name]
        if not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f"parameter {name} must be a finite number")
        if not low <= value <= high:
            raise ValueError(f"parameter {name}={value} outside [{low}, {high}]")
    return True


def check_series_consistency(series, population, tolerance=1e-6):
    """Check S, E, I, R series: finiteness, non-negativity and S+E+I+R = N."""
    issues = []
    arrays = {key: np.asarray(series[key], dtype=float)
              for key in ("S", "E", "I", "R")}
    lengths = {arr.size for arr in arrays.values()}
    if len(lengths) != 1:
        issues.append("series have different lengths")
        return issues
    for key, arr in arrays.items():
        if not np.all(np.isfinite(arr)):
            issues.append(f"{key}: non-finite values")
        if (arr < -tolerance).any():
            issues.append(f"{key}: negative values")
    total = sum(arrays.values())
    deviation = float(np.max(np.abs(total - population)) / population)
    if deviation > tolerance:
        issues.append(f"S+E+I+R deviates from N by relative {deviation:.2e}")
    for issue in issues:
        logger.warning("result consistency: %s", issue)
    return issues
