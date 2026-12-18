"""Data validation, parameter validity and result consistency checks."""

from __future__ import annotations

from typing import Dict, Iterable, List, Mapping, Sequence

import numpy as np
import pandas as pd


def check_parameter_validity(
    params: Mapping[str, float],
    nonnegative: Sequence[str] = (),
    positive: Sequence[str] = (),
) -> List[str]:
    """Return a list of problems with the given parameter values."""
    issues: List[str] = []
    for name in nonnegative:
        value = params.get(name)
        if value is None or not np.isfinite(float(value)) or float(value) < 0:
            issues.append(f"parameter {name} must be a finite value >= 0 (got {value})")
    for name in positive:
        value = params.get(name)
        if value is None or not np.isfinite(float(value)) or float(value) <= 0:
            issues.append(f"parameter {name} must be a finite value > 0 (got {value})")
    return issues


def check_dataframe_integrity(frame: pd.DataFrame, required: Iterable[str]) -> List[str]:
    """Check that required columns exist, values are numeric, non-negative and monotone."""
    if frame is None:
        return ["no data frame available"]
    issues: List[str] = []
    missing = [col for col in required if col not in frame.columns]
    if missing:
        issues.append(f"missing columns: {missing}")
    if frame.empty:
        issues.append("data frame is empty")
        return issues
    for col in required:
        if col == "date" or col not in frame.columns:
            continue
        values = pd.to_numeric(frame[col], errors="coerce")
        if values.isna().any():
            issues.append(f"{col}: contains missing or non-numeric values")
        if (values < 0).any():
            issues.append(f"{col}: contains negative values")
        arr = values.to_numpy(dtype=float)
        if arr.size > 1 and np.any(np.diff(arr) < 0):
            issues.append(f"{col}: cumulative series decreases at some dates")
    return issues


def check_result_consistency(
    result: Mapping[str, np.ndarray],
    keys: Sequence[str],
    population: float,
    expected_length: int,
    rel_tol: float = 1e-4,
) -> List[str]:
    """Check simulation output: lengths, finiteness, non-negativity and mass conservation."""
    missing = [key for key in keys if key not in result]
    if missing:
        return [f"missing result keys: {missing}"]
    issues: List[str] = []
    arrays: Dict[str, np.ndarray] = {}
    for key in keys:
        arr = np.asarray(result[key], dtype=float)
        if arr.shape != (expected_length,):
            issues.append(f"{key}: expected length {expected_length}, got shape {arr.shape}")
            continue
        if not np.all(np.isfinite(arr)):
            issues.append(f"{key}: contains non-finite values")
        if arr.min() < -rel_tol * population:
            issues.append(f"{key}: negative values (minimum {arr.min():.4g})")
        arrays[key] = arr
    if len(arrays) == len(keys) and population > 0:
        total = sum(arrays.values())
        deviation = float(np.max(np.abs(total - population))) / population
        if deviation > rel_tol:
            issues.append(f"compartments do not sum to the population (relative deviation {deviation:.3g})")
    return issues


def sanitize_series(values: Iterable[float]) -> np.ndarray:
    """Replace NaN values by linear interpolation and clip negative values to zero."""
    series = pd.Series(np.asarray(list(values), dtype=float))
    series = series.interpolate(limit_direction="both").fillna(0.0)
    return np.clip(series.to_numpy(dtype=float), 0.0, None)


def raise_on_issues(issues: Sequence[str], context: str) -> None:
    """Raise ValueError summarizing the issues if there are any."""
    if issues:
        raise ValueError(f"{context}: " + "; ".join(issues))
