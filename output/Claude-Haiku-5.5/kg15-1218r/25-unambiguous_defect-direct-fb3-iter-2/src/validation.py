"""Parameter validity checks, input integrity checks and result consistency checks.

Parameter problems are reported by raising ``ValueError`` with a descriptive message.
Data problems are returned as lists of human-readable issue strings so that callers
can log them without aborting the whole program.
"""

import logging
import math
from typing import Mapping, Optional, Sequence

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


def check_finite(name: str, value) -> float:
    """Convert ``value`` to float and make sure it is finite."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def check_positive(name: str, value) -> float:
    """Return ``value`` as float, requiring it to be strictly positive."""
    number = check_finite(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {number}")
    return number


def check_non_negative(name: str, value) -> float:
    """Return ``value`` as float, requiring it to be >= 0."""
    number = check_finite(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {number}")
    return number


def check_probability(name: str, value) -> float:
    """Return ``value`` as float, requiring it to lie in [0, 1]."""
    number = check_non_negative(name, value)
    if number > 1:
        raise ValueError(f"{name} must lie in [0, 1], got {number}")
    return number


def check_integer(name: str, value, minimum: int = 0) -> int:
    """Return ``value`` as int, requiring it to be integral and >= ``minimum``."""
    number = check_finite(name, value)
    if number != int(number) or number < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}, got {value!r}")
    return int(number)


def check_days(days) -> int:
    """Validate a simulation length in days (at least one day)."""
    return check_integer("days", days, minimum=1)


def check_time_step(dt) -> float:
    """Validate a time step (in days): it must satisfy 0 < dt <= 1."""
    number = check_finite("dt", dt)
    if not 0 < number <= 1:
        raise ValueError(f"dt must satisfy 0 < dt <= 1 (unit: day), got {number}")
    return number


def check_population_split(total: float, parts: Mapping[str, float], rel_tol: float = 1e-6) -> None:
    """Check that non-negative initial compartments add up to the total population."""
    for name, value in parts.items():
        check_non_negative(name, value)
    summed = float(sum(parts.values()))
    if abs(summed - total) > rel_tol * max(total, 1.0):
        raise ValueError(
            f"initial compartments sum to {summed}, but the population N is {total}"
        )


def check_result_consistency(
    result: Mapping[str, np.ndarray],
    total: Optional[float] = None,
    compartments: Optional[Sequence[str]] = None,
    rel_tol: float = 1e-5,
) -> list:
    """Check simulation output for NaN/inf values, negative counts and conservation.

    Returns a list of issue strings (empty when the result is consistent).
    """
    issues = []
    if compartments is None:
        compartments = [
            key for key, value in result.items()
            if isinstance(value, np.ndarray) and key != "time"
        ]
    scale = max(total or 1.0, 1.0)
    for key in compartments:
        arr = np.asarray(result[key], dtype=float)
        if not np.all(np.isfinite(arr)):
            issues.append(f"{key} contains non-finite values")
            continue
        if arr.size and float(arr.min()) < -rel_tol * scale:
            issues.append(f"{key} has negative values (min={float(arr.min()):.4g})")
    if total is not None and compartments:
        stacked = np.sum([np.asarray(result[k], dtype=float) for k in compartments], axis=0)
        deviation = float(np.max(np.abs(stacked - total)))
        if deviation > rel_tol * scale:
            issues.append(f"population not conserved (max deviation {deviation:.4g})")
    for issue in issues:
        logger.warning("result consistency: %s", issue)
    return issues


def check_dataframe_integrity(df: pd.DataFrame, required: Sequence[str]) -> list:
    """Check a data table for missing columns, nulls, duplicate dates and decreasing totals."""
    issues = []
    missing = [col for col in required if col not in df.columns]
    if missing:
        issues.append(f"missing columns: {', '.join(missing)}")
        return issues
    null_counts = df[list(required)].isna().sum()
    for col, count in null_counts.items():
        if count:
            issues.append(f"column '{col}' has {int(count)} missing value(s)")
    if "date" in df.columns and df["date"].duplicated().any():
        issues.append(f"{int(df['date'].duplicated().sum())} duplicated date(s)")
    for col in required:
        if col.startswith("cumulative_"):
            values = df[col].dropna().to_numpy(dtype=float)
            drops = int(np.sum(np.diff(values) < 0)) if values.size > 1 else 0
            if drops:
                issues.append(f"cumulative column '{col}' decreases {drops} time(s)")
    if (df[[c for c in required if c != "date" and c in df.columns]] < 0).any().any():
        issues.append("negative counts present")
    for issue in issues:
        logger.warning("data integrity: %s", issue)
    return issues
