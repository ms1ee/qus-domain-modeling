"""Data validation: input integrity, parameter validity and result consistency.

Every check returns a list of human-readable issue strings; an empty list
means the check passed. Callers decide whether to log or raise.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd


class ValidationError(ValueError):
    """Raised when a validation check that must pass does not."""


def check_dataframe_integrity(df, required_columns) -> list:
    """Check a data table for missing columns, gaps, duplicates and negatives.

    Cumulative fields are also checked to be non-decreasing.
    """
    issues = []
    if df is None:
        return ["data table is missing (None)"]
    if df.empty:
        return ["data table is empty"]
    for col in required_columns:
        if col not in df.columns:
            issues.append(f"missing required column '{col}'")
    if issues:
        return issues
    if "date" in df.columns:
        n_null = int(df["date"].isna().sum())
        if n_null:
            issues.append(f"{n_null} rows have invalid dates")
        n_dup = int(df["date"].dropna().duplicated().sum())
        if n_dup:
            issues.append(f"{n_dup} duplicate dates")
    for col in required_columns:
        if col == "date":
            continue
        values = pd.to_numeric(df[col], errors="coerce")
        n_nan = int(values.isna().sum())
        if n_nan:
            issues.append(f"column '{col}' has {n_nan} missing values")
        n_neg = int((values < 0).sum())
        if n_neg:
            issues.append(f"column '{col}' has {n_neg} negative values")
        if col.startswith("cumulative") and values.notna().all():
            if (np.diff(values.to_numpy(dtype=float)) < 0).any():
                issues.append(f"column '{col}' is not non-decreasing")
    return issues


def check_parameters(params: dict, rules: dict) -> list:
    """Check numeric parameters against (minimum, maximum) rules.

    Args:
        params: Parameter values by name.
        rules: dict mapping name to (minimum, maximum); None disables a bound.
    """
    issues = []
    for name, (low, high) in rules.items():
        if name not in params:
            issues.append(f"parameter '{name}' is missing")
            continue
        try:
            value = float(params[name])
        except (TypeError, ValueError):
            issues.append(f"parameter '{name}' is not numeric")
            continue
        if not math.isfinite(value):
            issues.append(f"parameter '{name}' is not finite")
            continue
        if low is not None and value < low:
            issues.append(f"parameter '{name}'={value} is below {low}")
        if high is not None and value > high:
            issues.append(f"parameter '{name}'={value} is above {high}")
    return issues


def check_result_consistency(result: dict, keys, population=None,
                             tol_rel: float = 1e-6) -> list:
    """Check model output for finiteness, non-negativity and conservation.

    Args:
        result: Model output containing arrays under ``keys``.
        keys: Compartment keys to check.
        population: If given, the sum of the compartments must equal it at
            every time point (within ``tol_rel`` relative tolerance).
        tol_rel: Relative tolerance for the conservation check.
    """
    issues = []
    arrays = {}
    for key in keys:
        if key not in result:
            issues.append(f"result lacks key '{key}'")
            continue
        arr = np.asarray(result[key], dtype=float)
        arrays[key] = arr
        if not np.all(np.isfinite(arr)):
            issues.append(f"'{key}' contains non-finite values")
        if np.any(arr < -tol_rel * max(1.0, float(np.max(np.abs(arr))))):
            issues.append(f"'{key}' contains negative values")
    if population is not None and arrays and len(arrays) == len(keys):
        total = np.sum(np.vstack(list(arrays.values())), axis=0)
        if np.any(np.abs(total - population) > tol_rel * abs(population) * 10):
            issues.append("compartments do not conserve the total population")
    return issues
