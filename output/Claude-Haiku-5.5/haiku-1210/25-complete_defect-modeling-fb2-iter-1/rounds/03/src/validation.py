"""Input validation, parameter checks and result consistency checks (PRD 2.6)."""

from __future__ import annotations

import logging
import math

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

EXPECTED_ROW_COUNT = 77
STATE_KEYS = ("S", "E", "I", "Sq", "Eq", "H", "R")


def check_raw_table(table, required_columns) -> list:
    """Return a list of human-readable integrity issues found in a raw table.

    An empty list means the table passed every check.
    """
    if table is None:
        return ["table is missing"]
    if table.empty:
        return ["table contains no rows"]
    missing = [column for column in required_columns if column not in table.columns]
    if missing:
        return [f"missing columns: {', '.join(missing)}"]

    issues = []
    if len(table) != EXPECTED_ROW_COUNT:
        issues.append(f"expected {EXPECTED_ROW_COUNT} rows, found {len(table)}")
    for column in required_columns:
        if column == "date":
            parsed = pd.to_datetime(table[column], errors="coerce")
            bad = int(parsed.isna().sum())
            if bad:
                issues.append(f"date: {bad} unparseable value(s)")
            if parsed.dropna().duplicated().any():
                issues.append("date: duplicated dates")
            continue
        numeric = pd.to_numeric(table[column], errors="coerce")
        missing_values = int(numeric.isna().sum())
        if missing_values:
            issues.append(f"{column}: {missing_values} missing or non-numeric value(s)")
        valid = numeric.dropna()
        if (valid < 0).any():
            issues.append(f"{column}: negative values present")
        if (valid.diff().dropna() < 0).any():
            issues.append(f"{column}: cumulative values decrease")
    return issues


def check_parameter(name: str, value, lower: float = 0.0, upper=None) -> float:
    """Validate that ``value`` is finite and lies inside [lower, upper].

    Raises:
        ValueError: when the value is not numeric or outside the allowed range.
    """
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be numeric, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    if number < lower or (upper is not None and number > upper):
        raise ValueError(f"{name}={number} is outside the valid range [{lower}, {upper}]")
    return number


def check_result_consistency(states: dict, population: float, tolerance: float = 1e-6) -> list:
    """Check that compartments sum to the population and stay non-negative and finite.

    Args:
        states: mapping of compartment name to array (keys not in STATE_KEYS are ignored).
        population: total population expected at every time point.
        tolerance: relative tolerance for the mass-balance check.

    Returns:
        A list of issue descriptions; empty when the results are consistent.
    """
    keys = [key for key in STATE_KEYS if key in states]
    if not keys:
        return ["no compartment arrays supplied"]
    arrays = {key: np.asarray(states[key], dtype=float) for key in keys}
    issues = []
    total = np.sum([arrays[key] for key in keys], axis=0)
    deviation = float(np.max(np.abs(total - population)))
    if deviation > tolerance * max(float(population), 1.0):
        issues.append(f"total population deviates from N by {deviation:.3e}")
    for key, values in arrays.items():
        if not np.all(np.isfinite(values)):
            issues.append(f"{key} contains non-finite values")
        if np.any(values < -tolerance * max(float(population), 1.0)):
            issues.append(f"{key} contains negative values")
    return issues
