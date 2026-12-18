"""Data validation helpers: input integrity, parameter validity and result
consistency checks, plus abnormal-value handling (PRD 2.6)."""

from __future__ import annotations

import logging
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

EXPECTED_ROWS = 77
EXPECTED_COLUMNS = 10
REQUIRED_FIELDS = (
    "date",
    "cumulative_confirmed",
    "cumulative_deaths",
    "cumulative_recovered",
)
NUMERIC_FIELDS = (
    "cumulative_confirmed",
    "cumulative_deaths",
    "cumulative_recovered",
)


def check_dataset_integrity(
    df: Optional[pd.DataFrame],
    source_columns: Optional[int] = None,
    expected_rows: int = EXPECTED_ROWS,
    expected_columns: int = EXPECTED_COLUMNS,
) -> List[str]:
    """Return a list of human-readable integrity issues (empty if none)."""
    if df is None:
        return ["no data loaded"]
    issues: List[str] = []
    if df.empty:
        issues.append("dataset is empty")
    for field in REQUIRED_FIELDS:
        if field not in df.columns:
            issues.append(f"required field missing: {field}")
    if source_columns is not None and source_columns != expected_columns:
        issues.append(
            f"source file has {source_columns} columns, expected {expected_columns}"
        )
    if len(df) != expected_rows:
        issues.append(f"dataset has {len(df)} rows, expected {expected_rows}")
    for column, count in df.isna().sum().items():
        if count > 0:
            issues.append(f"{column}: {int(count)} missing values")
    if "date" in df.columns and df["date"].duplicated().any():
        issues.append("duplicated dates found")
    for column in NUMERIC_FIELDS:
        if column in df.columns:
            values = pd.to_numeric(df[column], errors="coerce")
            if (values < 0).any():
                issues.append(f"{column}: negative values found")
            if not values.dropna().is_monotonic_increasing:
                issues.append(f"{column}: cumulative series is not monotonic")
    return issues


def check_parameter_validity(
    params: Mapping[str, float],
    bounds: Mapping[str, Tuple[Optional[float], Optional[float]]],
) -> List[str]:
    """Check that every parameter is finite and within its inclusive bounds."""
    issues: List[str] = []
    for name, value in params.items():
        try:
            number = float(value)
        except (TypeError, ValueError):
            issues.append(f"{name}: not a number ({value!r})")
            continue
        if not np.isfinite(number):
            issues.append(f"{name}: not finite ({number})")
            continue
        lower, upper = bounds.get(name, (None, None))
        if lower is not None and number < lower:
            issues.append(f"{name}: {number} below lower bound {lower}")
        if upper is not None and number > upper:
            issues.append(f"{name}: {number} above upper bound {upper}")
    return issues


def check_result_consistency(
    result: Mapping[str, np.ndarray],
    keys: Sequence[str],
    total: Optional[float] = None,
    rel_tol: float = 1e-6,
) -> List[str]:
    """Check finiteness, non-negativity and conservation of the population."""
    issues: List[str] = []
    arrays: Dict[str, np.ndarray] = {}
    scale = max(float(total) if total else 1.0, 1.0)
    for key in keys:
        if key not in result:
            issues.append(f"missing result key: {key}")
            continue
        array = np.asarray(result[key], dtype=float)
        if not np.all(np.isfinite(array)):
            issues.append(f"{key}: non-finite values")
        if np.any(array < -rel_tol * scale):
            issues.append(f"{key}: negative values")
        arrays[key] = array
    if total is not None and arrays and len(arrays) == len(keys):
        summed = sum(arrays.values())
        deviation = float(np.max(np.abs(summed - total)))
        if deviation > rel_tol * scale:
            issues.append(
                f"compartments deviate from total {total} by {deviation:.4g}"
            )
    return issues


def sanitize_series(values: Sequence[float], name: str) -> np.ndarray:
    """Replace NaN/inf entries with zero, logging a warning when that happens."""
    array = np.asarray(values, dtype=float).copy()
    bad = ~np.isfinite(array)
    if bad.any():
        logger.warning("%s: replacing %d non-finite values with 0", name, int(bad.sum()))
        array[bad] = 0.0
    return array
