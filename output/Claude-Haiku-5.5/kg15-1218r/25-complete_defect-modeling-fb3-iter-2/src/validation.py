"""Input validation, data integrity and result consistency checks.

All validation helpers raise ``ValueError`` with a descriptive message when a
hard error is detected. Soft problems (for example abnormal data values that
can be repaired) are returned as lists of warning strings so that callers can
log them and continue.
"""

import math

import numpy as np


def to_positive_int(value, name):
    """Convert ``value`` to a strictly positive integer.

    Raises ValueError if the value is not an integer or is not positive.
    """
    try:
        ival = int(value)
        fval = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be an integer, got {value!r}") from exc
    if ival != fval or ival <= 0:
        raise ValueError(f"{name} must be a positive integer, got {value!r}")
    return ival


def check_number(name, value, minimum=None, maximum=None, strict_minimum=False):
    """Validate that ``value`` is a finite number inside the given bounds.

    Returns the value converted to float.
    """
    try:
        fval = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(fval):
        raise ValueError(f"{name} must be finite, got {value!r}")
    if minimum is not None:
        if strict_minimum and fval <= minimum:
            raise ValueError(f"{name} must be greater than {minimum}, got {fval}")
        if not strict_minimum and fval < minimum:
            raise ValueError(f"{name} must be at least {minimum}, got {fval}")
    if maximum is not None and fval > maximum:
        raise ValueError(f"{name} must be at most {maximum}, got {fval}")
    return fval


def check_dt(dt):
    """Validate a time step: it must satisfy 0 < dt <= 1 (in days)."""
    return check_number("dt", dt, 0.0, 1.0, strict_minimum=True)


def check_compartments(total_population, compartments, tol=1e-6):
    """Check that initial compartments are non-negative and sum to N."""
    for name, value in compartments.items():
        if value < -tol:
            raise ValueError(f"initial compartment {name} is negative: {value}")
    total = float(sum(compartments.values()))
    if abs(total - total_population) > tol * max(total_population, 1.0):
        raise ValueError(
            f"initial compartments sum to {total}, but total population N={total_population}"
        )


def check_finite_array(name, array):
    """Return ``array`` as a float ndarray, raising ValueError on NaN/inf."""
    arr = np.asarray(array, dtype=float)
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contains non-finite values")
    return arr


def clean_non_negative(name, array):
    """Clip negative entries to zero.

    Returns a tuple ``(clipped_array, warnings)``.
    """
    arr = np.asarray(array, dtype=float)
    warnings = []
    negatives = int(np.sum(arr < 0))
    if negatives:
        warnings.append(f"{name}: {negatives} negative value(s) clipped to 0")
    return np.clip(arr, 0.0, None), warnings


def check_conservation(result, total_population, keys, rel_tol=1e-3):
    """Verify that the sum of the given compartments stays close to N.

    Returns a list of warnings (empty when the check passes).
    """
    total = np.sum([np.asarray(result[k], dtype=float) for k in keys], axis=0)
    max_dev = float(np.max(np.abs(total - total_population)))
    if max_dev > rel_tol * total_population:
        return [
            f"population conservation deviation {max_dev:.4g} exceeds "
            f"{rel_tol * total_population:.4g}"
        ]
    return []


def check_dataframe_integrity(df, required_columns, expected_rows=None, expected_columns=None):
    """Check a pandas DataFrame for structural problems.

    Returns a list of issue descriptions (empty when the table is intact).
    """
    if df is None:
        return ["no data table available"]
    issues = []
    missing = [c for c in required_columns if c not in df.columns]
    if missing:
        issues.append(f"missing required columns: {missing}")
    if expected_rows is not None and len(df) != expected_rows:
        issues.append(f"row count {len(df)} differs from expected {expected_rows}")
    if expected_columns is not None and df.shape[1] != expected_columns:
        issues.append(f"column count {df.shape[1]} differs from expected {expected_columns}")
    na_count = int(df.isna().sum().sum())
    if na_count:
        issues.append(f"table contains {na_count} missing cell(s)")
    return issues


def check_monotonic(name, series):
    """Warn when a supposedly cumulative series decreases."""
    values = np.asarray(series, dtype=float)
    if values.size < 2:
        return []
    decreases = int(np.sum(np.diff(values) < 0))
    if decreases:
        return [f"{name}: cumulative series decreases {decreases} time(s)"]
    return []
