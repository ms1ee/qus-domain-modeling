"""Result-data consistency checks and handling of abnormal values."""

import logging

import numpy as np

logger = logging.getLogger(__name__)

COMPARTMENTS = ("S", "E", "I", "R", "Sq", "Eq", "H")


def check_result_consistency(result, N, tolerance=1e-3):
    """Check a simulation result dictionary for consistency.

    Verifies that the compartments are finite, non-negative (within tolerance)
    and that their sum is conserved at the total population ``N``.

    Returns a list of human-readable issue strings (empty when consistent).
    """
    issues = []
    keys = [key for key in COMPARTMENTS if key in result]
    if not keys:
        return ["no compartment arrays found in result"]

    arrays = {key: np.asarray(result[key], dtype=float) for key in keys}
    lengths = {arr.shape[0] for arr in arrays.values()}
    if len(lengths) > 1:
        issues.append("compartment arrays have different lengths")
        return issues

    for key, arr in arrays.items():
        if not np.all(np.isfinite(arr)):
            issues.append(f"{key} contains non-finite values")
        elif arr.min() < -tolerance * N:
            issues.append(f"{key} has negative values (min {arr.min():.3g})")

    total = np.zeros_like(next(iter(arrays.values())))
    for arr in arrays.values():
        total = total + arr
    deviation = float(np.max(np.abs(total - N))) / float(N)
    if deviation > tolerance:
        issues.append(f"population not conserved: max relative deviation {deviation:.3g}")
    return issues


def log_issues(name, issues):
    """Log the outcome of a consistency check and return True when it passed."""
    if issues:
        for issue in issues:
            logger.warning("[%s] consistency issue: %s", name, issue)
        return False
    logger.info("[%s] consistency check passed", name)
    return True
