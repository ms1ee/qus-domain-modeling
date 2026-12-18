"""Input integrity, parameter validity and result consistency checks."""

import logging

import numpy as np

logger = logging.getLogger(__name__)

COMPARTMENTS = ("S", "E", "Sq", "Eq", "I", "H", "R")


def check_series_integrity(series):
    """Check that series have equal lengths and only finite, non-negative values.

    Returns:
        List of human-readable issue strings (empty if none).
    """
    issues = []
    lengths = {}
    for name, values in series.items():
        if name == "date":
            continue
        arr = np.asarray(values, dtype=float)
        lengths[name] = arr.size
        if not np.all(np.isfinite(arr)):
            issues.append(f"series '{name}' contains NaN or infinite values")
        if np.any(arr < 0):
            issues.append(f"series '{name}' contains negative values")
    if len(set(lengths.values())) > 1:
        issues.append(f"series have inconsistent lengths: {lengths}")
    for issue in issues:
        logger.warning(issue)
    return issues


def check_result_consistency(result, N, rtol=1e-6):
    """Verify that compartments are non-negative and sum to the population.

    Returns:
        True if consistent, False otherwise (a message is logged).
    """
    keys = [k for k in COMPARTMENTS if k in result]
    if not keys:
        logger.warning("no compartments found in result")
        return False
    stacked = np.vstack([np.asarray(result[k], dtype=float) for k in keys])
    if np.any(stacked < -1e-9):
        logger.warning("result contains negative compartment values")
        return False
    total = stacked.sum(axis=0)
    deviation = np.max(np.abs(total - N)) / max(N, 1.0)
    if deviation > rtol:
        logger.warning("compartments deviate from N by relative %.3g", deviation)
        return False
    return True


def sanitize_array(values, name):
    """Replace NaN/inf entries with zero, logging a warning when that happens."""
    arr = np.asarray(values, dtype=float)
    bad = ~np.isfinite(arr)
    if np.any(bad):
        logger.warning("%s contains %d non-finite values; replaced with 0", name, int(bad.sum()))
        arr = np.where(bad, 0.0, arr)
    return arr
