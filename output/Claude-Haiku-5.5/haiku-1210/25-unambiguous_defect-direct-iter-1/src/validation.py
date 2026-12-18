"""Data validation: input integrity, parameter validity and result consistency."""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping, Sequence, Tuple

import numpy as np
import pandas as pd

COMPARTMENTS = ("S", "E", "I", "R", "Sq", "Eq", "H")


def check_dataframe(df: pd.DataFrame | None, required_columns: Sequence[str]) -> List[str]:
    """Return a list of integrity problems found in ``df`` (empty if none)."""
    issues: List[str] = []
    if df is None:
        return ["data frame is None"]
    if df.empty:
        issues.append("data frame is empty")
    missing = [col for col in required_columns if col not in df.columns]
    if missing:
        issues.append(f"missing required columns: {missing}")
    if df.duplicated().any():
        issues.append("duplicated rows detected")
    return issues


def check_parameters(params: Mapping[str, Any],
                     ranges: Mapping[str, Tuple[float, float]]) -> List[str]:
    """Check that each named parameter is finite and inside its (low, high) range."""
    issues: List[str] = []
    for name, (low, high) in ranges.items():
        if name not in params:
            issues.append(f"parameter '{name}' is missing")
            continue
        try:
            value = float(params[name])
        except (TypeError, ValueError):
            issues.append(f"parameter '{name}' is not numeric: {params[name]!r}")
            continue
        if not np.isfinite(value) or not low <= value <= high:
            issues.append(f"parameter '{name}'={value} outside [{low}, {high}]")
    return issues


def check_result_consistency(result: Mapping[str, Any], population: float,
                             tolerance: float = 1e-3) -> List[str]:
    """Check finiteness, non-negativity, equal lengths and mass conservation.

    The sum of all compartments must match the population within a relative
    ``tolerance`` at every time point.
    """
    issues: List[str] = []
    names = [name for name in COMPARTMENTS if name in result]
    if not names:
        return ["result contains no compartments"]
    arrays = {name: np.asarray(result[name], dtype=float) for name in names}
    lengths = {arr.shape[0] for arr in arrays.values()}
    if len(lengths) > 1:
        issues.append(f"compartments have different lengths: {sorted(lengths)}")
    for name, arr in arrays.items():
        if not np.all(np.isfinite(arr)):
            issues.append(f"non-finite values in {name}")
        if arr.size and np.min(arr) < -tolerance * max(population, 1.0):
            issues.append(f"negative values in {name}")
    total = sum(arrays.values())
    if population > 0 and total.size:
        deviation = float(np.max(np.abs(total - population)) / population)
        if deviation > tolerance:
            issues.append(f"compartment total deviates from population by {deviation:.2e}")
    return issues


def report_issues(label: str, issues: Iterable[str], logger) -> bool:
    """Log issues for ``label``; returns True when there are no issues."""
    issues = list(issues)
    if not issues:
        logger.info("%s: consistency checks passed", label)
        return True
    for issue in issues:
        logger.warning("%s: %s", label, issue)
    return False
