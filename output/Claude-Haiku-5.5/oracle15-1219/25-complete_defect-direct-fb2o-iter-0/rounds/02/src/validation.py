"""Input data integrity, parameter validity and result consistency checks."""

import numpy as np
import pandas as pd


def check_raw_table(df, required_columns):
    """Return a list of human-readable integrity issues for a raw table."""
    issues = []
    if df is None or df.empty:
        issues.append("table is empty")
        return issues
    missing = [col for col in required_columns if col not in df.columns]
    if missing:
        issues.append(f"missing columns: {missing}")
    for col in required_columns:
        if col not in df.columns or col == "date":
            continue
        values = pd.to_numeric(df[col], errors="coerce")
        n_bad = int(values.isna().sum())
        if n_bad:
            issues.append(f"{col}: {n_bad} non-numeric or missing values")
        if (values.dropna() < 0).any():
            issues.append(f"{col}: contains negative values")
        if (values.diff().dropna() < 0).any():
            issues.append(f"{col}: cumulative series decreases somewhere")
    return issues


def check_parameters(params, rules):
    """Raise ValueError if any parameter is missing, non-finite or out of range.

    rules maps a parameter name to a (low, high) tuple; None means unbounded.
    """
    for name, (low, high) in rules.items():
        if name not in params:
            raise ValueError(f"missing parameter '{name}'")
        try:
            number = float(params[name])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"parameter '{name}' must be numeric") from exc
        if not np.isfinite(number):
            raise ValueError(f"parameter '{name}' must be finite")
        if low is not None and number < low:
            raise ValueError(f"parameter '{name}'={number} is below {low}")
        if high is not None and number > high:
            raise ValueError(f"parameter '{name}'={number} is above {high}")


def check_result_consistency(result, population, compartments=None, tol=1e-6):
    """Return a list of issues: negative values, non-finite values, mass drift."""
    issues = []
    if compartments is None:
        compartments = [key for key in ("S", "E", "I", "R", "Sq", "Eq", "H")
                        if key in result]
    arrays = {}
    for key in compartments:
        arr = np.asarray(result[key], dtype=float)
        arrays[key] = arr
        if not np.all(np.isfinite(arr)):
            issues.append(f"{key}: non-finite values")
        if np.any(arr < -tol * max(population, 1.0)):
            issues.append(f"{key}: negative values")
    if arrays:
        total = sum(arrays.values())
        drift = float(np.max(np.abs(total - population)))
        if drift > tol * max(population, 1.0):
            issues.append(f"compartments do not sum to population (max drift {drift:.4g})")
    return issues


def clean_series(values):
    """Replace non-finite entries by linear interpolation and clip negatives to 0.

    Returns (cleaned_array, number_of_repaired_entries).
    """
    arr = np.asarray(values, dtype=float).copy()
    bad = ~np.isfinite(arr)
    repaired = int(bad.sum())
    if repaired:
        valid = np.flatnonzero(~bad)
        if valid.size == 0:
            arr[:] = 0.0
        else:
            arr[bad] = np.interp(np.flatnonzero(bad), valid, arr[valid])
    negatives = arr < 0
    repaired += int(negatives.sum())
    arr[negatives] = 0.0
    return arr, repaired
