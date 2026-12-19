"""Validation utilities: input integrity, parameter validity and result consistency."""

import logging

import numpy as np

from models._common import require_number

logger = logging.getLogger(__name__)


def check_parameter(name, value, minimum=0.0, maximum=None):
    """Return ``value`` as a float after checking it lies inside the bounds."""
    number = require_number(name, value, minimum)
    if maximum is not None and number > maximum:
        raise ValueError(f"{name} must be <= {maximum}, got {number}")
    return number


def check_result_consistency(name, result, keys, population=None, tolerance=1e-4):
    """Check finiteness, non-negativity and (optionally) the population total.

    Returns a list of human-readable issue strings (empty when consistent).
    """
    issues = []
    for key in keys:
        if key not in result:
            issues.append(f"{name}: missing compartment {key}")
            continue
        arr = np.asarray(result[key], dtype=float)
        if not np.all(np.isfinite(arr)):
            issues.append(f"{name}: {key} contains non-finite values")
        if np.any(arr < -1e-6):
            issues.append(f"{name}: {key} contains negative values")
    if population is not None and all(k in result for k in keys):
        total = np.sum([np.asarray(result[k], dtype=float) for k in keys], axis=0)
        deviation = float(np.max(np.abs(total - population)))
        if deviation > tolerance * max(1.0, population):
            issues.append(f"{name}: compartments deviate from N by up to {deviation:.6g}")
    return issues


def check_dataframe_integrity(df, required_columns):
    """Return issues for a DataFrame that is empty or misses required columns."""
    if df is None:
        return ["data frame is None"]
    issues = []
    if df.empty:
        issues.append("data frame is empty")
    missing = [c for c in required_columns if c not in df.columns]
    if missing:
        issues.append(f"data frame misses columns: {missing}")
    return issues


def log_issues(issues, context):
    """Log each issue as a warning and return True when there were none."""
    for issue in issues:
        logger.warning("[%s] %s", context, issue)
    if not issues:
        logger.info("[%s] consistency checks passed", context)
    return not issues
