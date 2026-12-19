"""Data-integrity, parameter-validity and result-consistency checks."""

import logging

import numpy as np

LOGGER = logging.getLogger(__name__)


def check_raw_frame(frame, required_columns, expected_rows=None):
    """Return a list of human-readable integrity issues for a raw table."""
    issues = []
    if frame is None:
        return ["no data frame available"]
    missing = [col for col in required_columns if col not in frame.columns]
    if missing:
        issues.append(f"missing columns: {missing}")
        return issues
    if frame.empty:
        issues.append("data frame is empty")
    if expected_rows is not None and len(frame) != expected_rows:
        issues.append(f"expected {expected_rows} rows, found {len(frame)}")
    for col in required_columns:
        if col == "date":
            continue
        if frame[col].isna().any():
            issues.append(f"column {col!r} contains missing values")
        if (frame[col].diff().dropna() < 0).any():
            issues.append(f"column {col!r} is not non-decreasing")
    if "date" in frame.columns and frame["date"].duplicated().any():
        issues.append("duplicate dates present")
    return issues


def check_parameter_values(name, params, positive=(), nonnegative=()):
    """Raise ValueError when a parameter dictionary violates sign rules."""
    for key in positive:
        value = params.get(key)
        if value is None or not np.isfinite(float(value)) or float(value) <= 0:
            raise ValueError(f"{name}: parameter {key!r} must be > 0, got {value!r}")
    for key in nonnegative:
        value = params.get(key)
        if value is None or not np.isfinite(float(value)) or float(value) < 0:
            raise ValueError(f"{name}: parameter {key!r} must be >= 0, got {value!r}")


def check_non_negative(result, keys):
    """Return issues for negative values in the requested result arrays."""
    issues = []
    for key in keys:
        if key in result and np.min(result[key]) < -1e-8:
            issues.append(f"{key} has negative values (min {np.min(result[key]):.3g})")
    return issues


def check_result_consistency(result, population, keys, rel_tol=1e-6):
    """Verify that compartments sum to the total population at every day."""
    arrays = [np.asarray(result[key], dtype=float) for key in keys if key in result]
    if not arrays:
        return ["no compartments available for consistency check"]
    total = np.sum(arrays, axis=0)
    deviation = float(np.max(np.abs(total - population)))
    if deviation > rel_tol * max(population, 1.0):
        return [f"compartments deviate from population by up to {deviation:.4g}"]
    return []


def sanitize_series(values, name):
    """Replace non-finite entries by forward filling and log the repairs."""
    arr = np.asarray(values, dtype=float).copy()
    bad = ~np.isfinite(arr)
    if bad.any():
        LOGGER.warning("%s: replacing %d non-finite values", name, int(bad.sum()))
        last = 0.0
        for idx in range(arr.size):
            if bad[idx]:
                arr[idx] = last
            else:
                last = arr[idx]
    return arr
