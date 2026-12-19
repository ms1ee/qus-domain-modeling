"""Data validation, abnormal-data handling, and result consistency checks."""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd

LOGGER = logging.getLogger(__name__)


def validate_dataframe(frame, required_columns) -> list:
    """Return a list of human-readable integrity problems for a table."""
    issues = []
    if frame is None:
        return ["data frame is missing"]
    if frame.empty:
        issues.append("data frame is empty")
    for column in required_columns:
        if column not in frame.columns:
            issues.append(f"missing required column '{column}'")
        else:
            missing = int(frame[column].isna().sum())
            if missing:
                issues.append(f"column '{column}' has {missing} missing values")
    return issues


def clean_cumulative_series(values, name: str) -> np.ndarray:
    """Repair a cumulative count series.

    Missing values are interpolated, negative values are set to zero, and the
    series is forced to be non-decreasing, since cumulative counts cannot fall.
    """
    arr = np.asarray(values, dtype=float)
    if arr.size == 0:
        raise ValueError(f"{name} is empty")
    n_missing = int(np.isnan(arr).sum())
    if n_missing:
        LOGGER.warning("%s has %d missing values; interpolating", name, n_missing)
    filled = pd.Series(arr).interpolate(limit_direction="both").to_numpy()
    filled = np.nan_to_num(filled, nan=0.0, posinf=0.0, neginf=0.0)
    n_negative = int(np.sum(filled < 0))
    if n_negative:
        LOGGER.warning("%s has %d negative values; clipping to zero", name, n_negative)
    filled = np.maximum(filled, 0.0)
    return np.maximum.accumulate(filled)


def check_finite(name: str, values) -> None:
    """Raise ValueError when an array contains NaN or infinite entries."""
    arr = np.asarray(values, dtype=float)
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contains non-finite values")


def validate_model_output(output: dict, population: float, keys=("S", "E", "I", "R"),
                          rel_tolerance: float = 1e-6) -> list:
    """Check a simulation result for finiteness, sign, length, and conservation."""
    issues = []
    present = [key for key in keys if key in output]
    if not present:
        return ["no compartment arrays found in model output"]
    arrays = {key: np.asarray(output[key], dtype=float) for key in present}
    lengths = {arr.size for arr in arrays.values()}
    if len(lengths) > 1:
        issues.append("compartment arrays have different lengths")
        return issues
    for key, arr in arrays.items():
        if not np.all(np.isfinite(arr)):
            issues.append(f"{key} contains non-finite values")
        if np.any(arr < -rel_tolerance * population):
            issues.append(f"{key} contains negative values")
    total = sum(arrays.values())
    deviation = float(np.max(np.abs(total - population)))
    if deviation > rel_tolerance * population:
        issues.append(f"total population not conserved (max deviation {deviation:.3g})")
    return issues
