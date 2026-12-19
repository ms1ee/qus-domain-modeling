"""Data integrity, parameter validity and result consistency checks."""

import logging
import math

import numpy as np

logger = logging.getLogger(__name__)

REQUIRED_COLUMNS = (
    "date",
    "cumulative_confirmed",
    "cumulative_deaths",
    "cumulative_recovered",
)


def check_data_integrity(table):
    """Return a list of human-readable integrity issues for a standard table."""
    issues = []
    if table is None:
        return ["data table is missing"]
    missing = [col for col in REQUIRED_COLUMNS if col not in table.columns]
    if missing:
        issues.append(f"missing columns: {missing}")
        return issues
    for col in REQUIRED_COLUMNS[1:]:
        values = table[col]
        n_nan = int(values.isna().sum())
        if n_nan:
            issues.append(f"{n_nan} missing values in {col}")
        valid = values.dropna()
        if (valid < 0).any():
            issues.append(f"negative values in {col}")
        if not valid.is_monotonic_increasing:
            issues.append(f"{col} is not non-decreasing")
    if table["date"].duplicated().any():
        issues.append("duplicate dates found")
    recovered_total = table["cumulative_deaths"] + table["cumulative_recovered"]
    exceed = int((recovered_total > table["cumulative_confirmed"]).sum())
    if exceed:
        issues.append(f"{exceed} rows where deaths+recovered exceed confirmed")
    return issues


def check_parameter_validity(name, value, low=0.0, high=math.inf):
    """Return True when ``value`` is finite and inside [low, high]."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        logger.warning("%s is not numeric: %r", name, value)
        return False
    if not math.isfinite(number) or number < low or number > high:
        logger.warning("%s=%s outside valid range [%s, %s]",
                       name, number, low, high)
        return False
    return True


def check_result_consistency(result, keys, total, tol=1e-6):
    """Check that compartments are finite, non-negative and sum to ``total``.

    Returns a list of issue strings; an empty list means the result is
    consistent.
    """
    issues = []
    arrays = []
    for key in keys:
        if key not in result:
            issues.append(f"result is missing key {key}")
            continue
        arr = np.asarray(result[key], dtype=float)
        arrays.append(arr)
        if not np.all(np.isfinite(arr)):
            issues.append(f"non-finite values in {key}")
        if np.any(arr < -tol * max(total, 1.0)):
            issues.append(f"negative values in {key}")
    if arrays and len(arrays) == len(keys):
        totals = np.sum(arrays, axis=0)
        deviation = float(np.max(np.abs(totals - total)))
        if deviation > tol * max(total, 1.0) * 10:
            issues.append(f"compartments deviate from total by {deviation:.3g}")
    for issue in issues:
        logger.warning("consistency check: %s", issue)
    return issues
