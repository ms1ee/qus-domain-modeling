"""Validation helpers for configuration values, data tables and simulation results."""

from __future__ import annotations

import math
from typing import Iterable, List, Mapping, Optional, Sequence

import numpy as np
import pandas as pd


def check_finite_number(name: str, value) -> float:
    """Convert ``value`` to a finite float or raise ValueError."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got bool {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def check_non_negative(name: str, value) -> float:
    """Return ``value`` as float after checking it is >= 0."""
    number = check_finite_number(name, value)
    if number < 0:
        raise ValueError(f"{name} must be >= 0, got {number}")
    return number


def check_positive(name: str, value) -> float:
    """Return ``value`` as float after checking it is > 0."""
    number = check_finite_number(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be > 0, got {number}")
    return number


def check_probability(name: str, value) -> float:
    """Return ``value`` as float after checking it lies in [0, 1]."""
    number = check_finite_number(name, value)
    if not 0.0 <= number <= 1.0:
        raise ValueError(f"{name} must be in [0, 1], got {number}")
    return number


def check_integer(name: str, value, minimum: Optional[int] = None) -> int:
    """Return ``value`` as int after checking it is integral and not below ``minimum``."""
    number = check_finite_number(name, value)
    if not number.is_integer():
        raise ValueError(f"{name} must be an integer, got {value!r}")
    result = int(number)
    if minimum is not None and result < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {result}")
    return result


def check_time_step(name: str, value) -> float:
    """Check that the time step lies in (0, 1] and that 1/step is an integer."""
    dt = check_finite_number(name, value)
    if not 0.0 < dt <= 1.0:
        raise ValueError(f"{name} must be in (0, 1], got {dt}")
    steps = 1.0 / dt
    if abs(steps - round(steps)) > 1e-9:
        raise ValueError(f"1/{name} must be an integer, got {dt}")
    return dt


def check_required_keys(name: str, mapping: Mapping, required: Iterable[str]) -> None:
    """Raise ValueError if any required key is missing from ``mapping``."""
    missing = [key for key in required if key not in mapping]
    if missing:
        raise ValueError(f"{name} is missing required keys: {', '.join(missing)}")


def check_dataframe_integrity(table: Optional[pd.DataFrame],
                              required_columns: Sequence[str],
                              numeric_columns: Sequence[str] = (),
                              expected_rows: Optional[int] = None) -> List[str]:
    """Return a list of human-readable integrity problems for a data table."""
    issues: List[str] = []
    if table is None:
        return ["data table is missing"]
    missing = [column for column in required_columns if column not in table.columns]
    if missing:
        issues.append("missing columns: " + ", ".join(missing))
        return issues
    if table.empty:
        issues.append("data table is empty")
        return issues
    if expected_rows is not None and len(table) != expected_rows:
        issues.append(f"expected {expected_rows} rows, found {len(table)}")
    for column in numeric_columns:
        values = pd.to_numeric(table[column], errors="coerce")
        bad = int(values.isna().sum())
        if bad:
            issues.append(f"column '{column}' has {bad} missing or non-numeric values")
        negative = int((values < 0).sum())
        if negative:
            issues.append(f"column '{column}' has {negative} negative values")
    return issues


def check_monotonic(values: Sequence[float], name: str) -> List[str]:
    """Report decreases in a cumulative series."""
    arr = np.asarray(values, dtype=float)
    if arr.size < 2:
        return []
    decreases = int(np.sum(np.diff(arr) < 0))
    if decreases:
        return [f"cumulative series '{name}' decreases {decreases} times"]
    return []


def check_series_consistency(arrays: Mapping[str, Sequence[float]],
                             population: Optional[float],
                             rel_tol: float = 1e-3) -> List[str]:
    """Check finiteness, non-negativity and conservation of total population."""
    issues: List[str] = []
    for name, values in arrays.items():
        arr = np.asarray(values, dtype=float)
        if not np.all(np.isfinite(arr)):
            issues.append(f"{name} contains non-finite values")
        if arr.size and np.min(arr) < -1e-6:
            issues.append(f"{name} has negative values (min {np.min(arr):.4g})")
    state_keys = [key for key in ("S", "E", "I", "Sq", "Eq", "H", "R") if key in arrays]
    if population and "S" in state_keys and "R" in state_keys and len(state_keys) >= 2:
        total = sum(np.asarray(arrays[key], dtype=float) for key in state_keys)
        deviation = float(np.max(np.abs(total - population))) / float(population)
        if deviation > rel_tol:
            issues.append(f"population is not conserved (max relative deviation {deviation:.3g})")
    return issues
