"""Data integrity, parameter validity and result consistency checks."""

from __future__ import annotations

import logging
import math
from typing import Dict, Iterable, List, Optional, Sequence

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

NUMERIC_COLUMNS = ("cumulative_confirmed", "cumulative_deaths",
                   "cumulative_recovered")


def check_dataframe_integrity(frame: Optional[pd.DataFrame],
                              required: Sequence[str] = ("date",)
                              + NUMERIC_COLUMNS) -> List[str]:
    """Return a list of integrity problems in a standardised data table."""
    issues: List[str] = []
    if frame is None or frame.empty:
        return ["data frame is empty or missing"]
    for column in required:
        if column not in frame.columns:
            issues.append(f"missing column '{column}'")
    if "date" in frame.columns and frame["date"].isna().any():
        issues.append("invalid dates present")
    for column in NUMERIC_COLUMNS:
        if column not in frame.columns:
            continue
        values = frame[column]
        if values.isna().any():
            issues.append(f"'{column}' has missing values")
        if (values < 0).any():
            issues.append(f"'{column}' has negative values")
        if (values.diff() < 0).any():
            issues.append(f"'{column}' is not non-decreasing")
    return issues


def check_parameter_validity(params: Dict[str, float]) -> List[str]:
    """Check that all parameter values are finite and non-negative."""
    issues = []
    for name, value in params.items():
        if value is None:
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            issues.append(f"parameter '{name}' is not numeric")
            continue
        if not math.isfinite(number):
            issues.append(f"parameter '{name}' is not finite")
        elif number < 0:
            issues.append(f"parameter '{name}' is negative ({number})")
    return issues


def check_result_consistency(result: Dict[str, np.ndarray],
                             keys: Iterable[str], expected_length: int,
                             population: Optional[float] = None,
                             rel_tol: float = 1e-4) -> List[str]:
    """Check shape, finiteness, non-negativity and conservation of results."""
    issues: List[str] = []
    keys = list(keys)
    for key in keys:
        if key not in result:
            issues.append(f"missing result key '{key}'")
            continue
        arr = np.asarray(result[key], dtype=float)
        if arr.size != expected_length:
            issues.append(f"'{key}' has {arr.size} values, expected "
                          f"{expected_length}")
        if not np.all(np.isfinite(arr)):
            issues.append(f"'{key}' contains non-finite values")
        elif arr.size and arr.min() < -1e-6:
            issues.append(f"'{key}' has negative values (min {arr.min():.3g})")
    if population is not None and all(k in result for k in keys):
        total = sum(np.asarray(result[k], dtype=float) for k in keys)
        deviation = float(np.max(np.abs(total - population)) / population)
        if deviation > rel_tol:
            issues.append("compartments do not sum to the population "
                          f"(max relative deviation {deviation:.2e})")
    return issues


def log_issues(label: str, issues: List[str]) -> None:
    """Log validation issues, or a single OK message if there are none."""
    if not issues:
        logger.info("%s: validation passed", label)
        return
    for issue in issues:
        logger.warning("%s: %s", label, issue)
