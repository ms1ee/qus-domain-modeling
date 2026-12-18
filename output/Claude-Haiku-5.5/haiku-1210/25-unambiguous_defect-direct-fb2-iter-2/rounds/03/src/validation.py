"""Input integrity, parameter validity and result consistency checks."""

import logging
import math
from typing import Dict, Iterable, List, Sequence

import numpy as np

LOGGER = logging.getLogger("epidemic")


def check_raw_frame(df, required_columns: Sequence[str]) -> List[str]:
    """Return a list of integrity issues for a standardised raw data frame."""
    issues: List[str] = []
    if df is None or len(df) == 0:
        return ["data frame is empty"]
    for column in required_columns:
        if column not in df.columns:
            issues.append(f"missing column '{column}'")
            continue
        missing = int(df[column].isna().sum())
        if missing:
            issues.append(f"column '{column}' has {missing} missing values")
    return issues


def check_parameters(params: Dict[str, float]) -> List[str]:
    """Check that every parameter value is finite and non-negative."""
    issues = []
    for name, value in params.items():
        try:
            number = float(value)
        except (TypeError, ValueError):
            issues.append(f"parameter {name} is not numeric")
            continue
        if not math.isfinite(number):
            issues.append(f"parameter {name} is not finite")
        elif number < 0:
            issues.append(f"parameter {name} is negative ({number})")
    return issues


def check_series_consistency(result: Dict, total: float, keys: Iterable[str],
                             tolerance: float = 1e-3) -> List[str]:
    """Check finiteness, non-negativity, equal lengths and mass conservation."""
    issues: List[str] = []
    arrays = {key: np.asarray(result[key], dtype=float) for key in keys if key in result}
    if not arrays:
        return ["no compartment series found in result"]
    for key, arr in arrays.items():
        if not np.all(np.isfinite(arr)):
            issues.append(f"{key} contains non-finite values")
        elif arr.size and np.min(arr) < -tolerance * total:
            issues.append(f"{key} has negative values (min {np.min(arr):.4g})")
    if len({arr.shape for arr in arrays.values()}) > 1:
        issues.append("compartment series have different shapes")
    else:
        stacked = np.sum(list(arrays.values()), axis=0)
        deviation = float(np.max(np.abs(stacked - total)))
        if deviation > tolerance * total:
            issues.append(f"compartments do not sum to {total} "
                          f"(max deviation {deviation:.4g})")
    return issues


def log_issues(context: str, issues: List[str]) -> bool:
    """Log issues for a named context. Returns True when no issue was found."""
    if not issues:
        LOGGER.info("%s: consistency checks passed", context)
        return True
    for issue in issues:
        LOGGER.warning("%s: %s", context, issue)
    return False
