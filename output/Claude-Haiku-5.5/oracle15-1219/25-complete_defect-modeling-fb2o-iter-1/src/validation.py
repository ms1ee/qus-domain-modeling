"""Input, parameter and result validation helpers."""

import math

import numpy as np


def check_data_integrity(frame, required_columns, min_rows=2):
    """Return a list of integrity problems for a DataFrame (empty if none)."""
    issues = []
    missing = [c for c in required_columns if c not in frame.columns]
    if missing:
        issues.append(f"missing columns: {missing}")
    if len(frame) < min_rows:
        issues.append(f"fewer than {min_rows} rows")
    for column in required_columns:
        if column in frame.columns:
            n_missing = int(frame[column].isna().sum())
            if n_missing:
                issues.append(f"{column} has {n_missing} missing values")
    return issues


def check_parameter_validity(params, positive=(), non_negative=(), fractions=()):
    """Raise ValueError if any listed parameter is missing or out of range."""
    for name in positive:
        value = params.get(name)
        if value is None or not math.isfinite(float(value)) or float(value) <= 0:
            raise ValueError(f"parameter {name} must be a positive finite number")
    for name in non_negative:
        value = params.get(name)
        if value is None or not math.isfinite(float(value)) or float(value) < 0:
            raise ValueError(f"parameter {name} must be a non-negative finite number")
    for name in fractions:
        value = params.get(name)
        if value is None or not 0.0 <= float(value) <= 1.0:
            raise ValueError(f"parameter {name} must lie in [0, 1]")


def check_result_consistency(arrays, population, keys=("S", "E", "I", "R"), tolerance=1e-6):
    """Check that compartments are finite, non-negative and sum to the population.

    Returns:
        list of issue strings (empty if the results are consistent).
    """
    issues = []
    present = [k for k in keys if k in arrays]
    if not present:
        return ["no compartments supplied"]
    for key in present:
        values = np.asarray(arrays[key], dtype=float)
        if not np.all(np.isfinite(values)):
            issues.append(f"{key} contains non-finite values")
        if np.any(values < -tolerance * max(population, 1.0)):
            issues.append(f"{key} contains negative values")
    if len(present) == len(keys):
        total = sum(np.asarray(arrays[k], dtype=float) for k in keys)
        deviation = float(np.max(np.abs(total - population)))
        if deviation > tolerance * max(population, 1.0):
            issues.append(f"compartments deviate from N by up to {deviation:.4g}")
    return issues


def sanitize_array(values, name, notes=None):
    """Replace NaN/inf entries by zero, recording the repair in ``notes``."""
    arr = np.asarray(values, dtype=float)
    bad = ~np.isfinite(arr)
    if bad.any():
        if notes is not None:
            notes.append(f"{name}: replaced {int(bad.sum())} non-finite values with 0")
        arr = np.where(bad, 0.0, arr)
    return arr
