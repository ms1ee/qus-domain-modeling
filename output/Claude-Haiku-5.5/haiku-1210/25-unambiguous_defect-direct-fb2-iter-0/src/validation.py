"""Input integrity, parameter validity and result consistency checks."""

import logging
import math

import numpy as np

logger = logging.getLogger(__name__)

COMPARTMENTS = ("S", "E", "I", "Sq", "Eq", "H", "R")


def _is_finite_number(value):
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def check_dataframe_integrity(df, required_columns):
    """Return a list of integrity problems found in a data frame."""
    issues = []
    if df is None:
        return ["data frame is None"]
    if df.empty:
        issues.append("data frame is empty")
    missing = [c for c in required_columns if c not in df.columns]
    if missing:
        issues.append(f"missing columns: {missing}")
    if "date" in df.columns and df["date"].duplicated().any():
        issues.append("duplicate dates found")
    for col in required_columns:
        if col == "date" or col not in df.columns:
            continue
        if df[col].isna().any():
            issues.append(f"column '{col}' has missing values")
        elif (df[col] < 0).any():
            issues.append(f"column '{col}' has negative values")
    for issue in issues:
        logger.warning("Data integrity issue: %s", issue)
    return issues


def check_parameters(params, positive=(), nonnegative=()):
    """Raise ValueError if any listed parameter is invalid."""
    problems = []
    for name in positive:
        value = params.get(name)
        if not _is_finite_number(value) or float(value) <= 0:
            problems.append(f"{name} must be positive (got {value!r})")
    for name in nonnegative:
        value = params.get(name)
        if not _is_finite_number(value) or float(value) < 0:
            problems.append(f"{name} must be non-negative (got {value!r})")
    if problems:
        raise ValueError("; ".join(problems))
    return True


def check_compartment_consistency(arrays, total, rel_tol=1e-2):
    """Check that compartments sum to the total population.

    Returns a dict with keys ``ok``, ``max_relative_deviation`` and
    ``negative_compartments``.
    """
    keys = [k for k in COMPARTMENTS if k in arrays]
    if not keys or total <= 0:
        return {"ok": False, "max_relative_deviation": float("nan"),
                "negative_compartments": []}
    summed = sum(np.asarray(arrays[k], dtype=float) for k in keys)
    max_dev = float(np.max(np.abs(summed - total))) / float(total)
    negative = [k for k in keys
                if np.min(np.asarray(arrays[k], dtype=float))
                < -1e-6 * total]
    ok = max_dev <= rel_tol and not negative
    if not ok:
        logger.warning("Consistency check failed: deviation %.4g, "
                       "negative compartments %s", max_dev, negative)
    return {"ok": ok, "max_relative_deviation": max_dev,
            "negative_compartments": negative}
