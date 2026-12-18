"""Validation helpers: parameter checks, input data integrity and result consistency."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np
import pandas as pd


def _to_float(name: str, value: Any) -> float:
    """Convert a value to a finite float or raise ValueError with a clear message."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got bool")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def require_non_negative(name: str, value: Any) -> float:
    """Return value as float; raise ValueError if it is negative."""
    number = _to_float(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {value!r}")
    return number


def require_positive(name: str, value: Any) -> float:
    """Return value as float; raise ValueError if it is not strictly positive."""
    number = _to_float(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {value!r}")
    return number


def require_probability(name: str, value: Any) -> float:
    """Return value as float; raise ValueError if outside [0, 1]."""
    number = _to_float(name, value)
    if not 0.0 <= number <= 1.0:
        raise ValueError(f"{name} must lie in [0, 1], got {value!r}")
    return number


def require_positive_int(name: str, value: Any) -> int:
    """Return value as an integer >= 1; raise ValueError otherwise."""
    number = _to_float(name, value)
    if number < 1 or not float(number).is_integer():
        raise ValueError(f"{name} must be a positive integer, got {value!r}")
    return int(number)


def check_compartments(population: int, compartments: Dict[str, Any]) -> float:
    """Check that initial compartments are non-negative and fit into the population."""
    total = 0.0
    for name, value in compartments.items():
        total += require_non_negative(name, value)
    if total > population + 1e-9:
        raise ValueError(
            f"initial compartments sum to {total:g}, exceeding population {population}"
        )
    return total


def check_mass_conservation(
    result: Dict[str, Any], keys: Sequence[str], population: float, tolerance: float = 1e-6
) -> Tuple[float, bool]:
    """Return (maximum relative deviation, passed) for the summed compartments."""
    total = np.zeros_like(np.asarray(result[keys[0]], dtype=float))
    for key in keys:
        total = total + np.asarray(result[key], dtype=float)
    deviation = float(np.max(np.abs(total - population)) / population)
    return deviation, deviation <= tolerance


def check_dataframe_integrity(frame: pd.DataFrame, required_columns: Sequence[str]) -> List[str]:
    """Return a list of human-readable integrity issues found in a table."""
    issues: List[str] = []
    if frame is None:
        return ["no data loaded"]
    if frame.empty:
        issues.append("table contains no rows")
    for column in required_columns:
        if column not in frame.columns:
            issues.append(f"missing required column '{column}'")
            continue
        missing = int(frame[column].isna().sum())
        if missing:
            issues.append(f"column '{column}' has {missing} missing value(s)")
    if "date" in frame.columns and frame["date"].duplicated().any():
        issues.append("duplicated dates found")
    for column in frame.columns:
        if column == "date":
            continue
        if pd.api.types.is_numeric_dtype(frame[column]) and (frame[column] < 0).any():
            issues.append(f"column '{column}' contains negative values")
    return issues
