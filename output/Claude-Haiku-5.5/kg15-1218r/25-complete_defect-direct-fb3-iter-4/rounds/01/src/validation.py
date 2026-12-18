"""Data validation: input integrity, parameter validity, result consistency and abnormal values."""

import math

import numpy as np

KEY_COLUMNS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
COMPARTMENTS = ("S", "E", "I", "R", "Sq", "Eq", "H")


def check_input_integrity(table, expected_rows=None):
    """Return a list of human-readable integrity issues for the standardised table."""
    issues = []
    if table is None:
        return ["no data table loaded"]
    for col in KEY_COLUMNS:
        if col not in table.columns:
            issues.append(f"missing column: {col}")
            continue
        n_nan = int(table[col].isna().sum())
        if n_nan:
            issues.append(f"{n_nan} missing values in {col}")
        if col != "date":
            values = table[col].to_numpy(dtype=float)
            finite = values[np.isfinite(values)]
            if finite.size and np.min(finite) < 0:
                issues.append(f"negative values in {col}")
            if finite.size > 1 and np.any(np.diff(finite) < 0):
                issues.append(f"cumulative series {col} decreases")
    if "date" in table.columns and table["date"].duplicated().any():
        issues.append("duplicate dates found")
    if expected_rows is not None and len(table) != expected_rows:
        issues.append(f"row count {len(table)} differs from expected {expected_rows}")
    return issues


def check_parameter_validity(params, bounds):
    """Raise ValueError if any parameter is non-finite or outside its (low, high) bound."""
    for name, value in params.items():
        if name not in bounds:
            continue
        low, high = bounds[name]
        if not math.isfinite(float(value)) or float(value) < low or float(value) > high:
            raise ValueError(f"parameter {name}={value} outside valid range [{low}, {high}]")


def check_result_consistency(result, population=None, rel_tol=1e-3):
    """Check finiteness, non-negativity and (optionally) mass conservation of a result.

    Returns:
        list of issue strings (empty when the result is consistent).
    """
    issues = []
    arrays = {}
    for key in COMPARTMENTS:
        if key in result:
            arrays[key] = np.asarray(result[key], dtype=float)
    if not arrays:
        return ["result contains no compartments"]
    for key, arr in arrays.items():
        if not np.all(np.isfinite(arr)):
            issues.append(f"non-finite values in {key}")
        elif np.min(arr) < -1e-6:
            issues.append(f"negative values in {key}")
    if population is not None and not issues:
        total = sum(arrays.values())
        max_dev = float(np.max(np.abs(total - population)))
        if max_dev > rel_tol * population:
            issues.append(f"mass not conserved: max deviation {max_dev:.4g}")
    return issues


def clean_abnormal(values):
    """Replace non-finite values by linear interpolation and clip negatives to zero.

    Returns:
        (cleaned array, number of corrected entries)
    """
    arr = np.asarray(values, dtype=float).copy()
    bad = ~np.isfinite(arr)
    fixed = int(bad.sum())
    if fixed:
        idx = np.arange(arr.size)
        good = ~bad
        if good.any():
            arr[bad] = np.interp(idx[bad], idx[good], arr[good])
        else:
            arr[bad] = 0.0
    negatives = arr < 0
    fixed += int(negatives.sum())
    arr[negatives] = 0.0
    return arr, fixed
