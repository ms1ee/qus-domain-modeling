"""Input, parameter and result validation helpers.

Validation functions return lists of ValidationIssue objects instead of
raising, so that callers can log every problem and decide how to proceed.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from typing import Iterable, Mapping, Sequence

import numpy as np
import pandas as pd


@dataclass
class ValidationIssue:
    """One validation finding."""

    severity: str  # "ERROR", "WARNING" or "INFO"
    message: str


def has_errors(issues: Iterable[ValidationIssue]) -> bool:
    """Return True if any issue has ERROR severity."""
    return any(issue.severity == "ERROR" for issue in issues)


def log_issues(logger: logging.Logger, issues: Iterable[ValidationIssue]) -> None:
    """Write validation issues to a logger using a matching level."""
    levels = {"ERROR": logging.ERROR, "WARNING": logging.WARNING, "INFO": logging.INFO}
    for issue in issues:
        logger.log(levels.get(issue.severity, logging.INFO), "[%s] %s", issue.severity, issue.message)


def check_dataframe_integrity(df: pd.DataFrame | None, required_columns: Sequence[str]) -> list[ValidationIssue]:
    """Check the integrity of a standardised epidemic table.

    Checks performed: non-empty table, presence of required columns, missing
    values, duplicated dates, negative counts and decreasing cumulative series.
    """
    if df is None or len(df) == 0:
        return [ValidationIssue("ERROR", "dataset contains no rows")]
    missing = [column for column in required_columns if column not in df.columns]
    if missing:
        return [ValidationIssue("ERROR", "missing columns: " + ", ".join(missing))]

    issues: list[ValidationIssue] = []
    if len(df) < 2:
        issues.append(ValidationIssue("WARNING", "fewer than two rows; trends cannot be checked"))
    for column, count in df[list(required_columns)].isna().sum().items():
        if count:
            issues.append(ValidationIssue("WARNING", f"{int(count)} missing values in '{column}'"))
    if "date" in df.columns and df["date"].duplicated().any():
        issues.append(ValidationIssue("WARNING", "duplicated dates found"))
    for column in required_columns:
        if column == "date":
            continue
        values = pd.to_numeric(df[column], errors="coerce")
        if (values < 0).any():
            issues.append(ValidationIssue("WARNING", f"negative values in '{column}'"))
        if (values.diff().dropna() < 0).any():
            issues.append(
                ValidationIssue("WARNING", f"'{column}' decreases; cumulative series should not decrease")
            )
    return issues


def check_parameters(params: Mapping[str, object]) -> list[ValidationIssue]:
    """Check numeric parameters for finiteness and sign.  Non-numeric entries are ignored."""
    issues: list[ValidationIssue] = []
    for name, value in params.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        if not math.isfinite(value):
            issues.append(ValidationIssue("ERROR", f"parameter '{name}' is not finite"))
        elif value < 0:
            issues.append(ValidationIssue("WARNING", f"parameter '{name}' is negative ({value})"))
    return issues


def check_result_consistency(
    result: Mapping[str, np.ndarray],
    population: float | None = None,
    keys: Sequence[str] | None = None,
    tol: float = 1e-6,
) -> list[ValidationIssue]:
    """Check simulation output: finiteness, non-negativity and population conservation."""
    keys = keys or ("S", "E", "I", "R", "Sq", "Eq", "H")
    issues: list[ValidationIssue] = []
    arrays = {}
    for key in keys:
        if key not in result:
            continue
        arr = np.asarray(result[key], dtype=float)
        arrays[key] = arr
        if not np.all(np.isfinite(arr)):
            issues.append(ValidationIssue("ERROR", f"non-finite values in compartment '{key}'"))
        if np.any(arr < -tol):
            issues.append(ValidationIssue("WARNING", f"negative values in compartment '{key}'"))
    if population is not None and arrays:
        total = sum(arrays.values())
        deviation = float(np.max(np.abs(total - population)))
        if deviation > tol * max(1.0, float(population)):
            issues.append(
                ValidationIssue("WARNING", f"population not conserved (max deviation {deviation:.3g})")
            )
    return issues
