"""Input integrity, parameter validity and result consistency checks."""

import logging
import math

import numpy as np

logger = logging.getLogger(__name__)


def check_parameters(section, params, required):
    """Return a list of problems with the numeric parameters of a model section."""
    issues = []
    for key in required:
        if key not in params:
            issues.append(f"[{section}] missing parameter '{key}'")
            continue
        try:
            value = float(params[key])
        except (TypeError, ValueError):
            issues.append(f"[{section}] parameter '{key}' is not numeric")
            continue
        if not math.isfinite(value):
            issues.append(f"[{section}] parameter '{key}' is not finite")
    return issues


def check_result_consistency(name, result, total, keys, tol=1e-3):
    """Check that the compartments are finite, non-negative and sum to ``total``.

    Logs every problem found and returns True only if no problem was found.
    """
    ok = True
    arrays = {}
    for key in keys:
        arr = np.asarray(result[key], dtype=float)
        arrays[key] = arr
        if not np.all(np.isfinite(arr)):
            logger.error("%s: compartment %s contains non-finite values", name, key)
            ok = False
        if np.any(arr < -tol * total):
            logger.warning("%s: compartment %s has negative values", name, key)
            ok = False
    if arrays:
        length = min(len(a) for a in arrays.values())
        summed = sum(a[:length] for a in arrays.values())
        max_dev = float(np.max(np.abs(summed - total)))
        if max_dev > tol * max(total, 1.0):
            logger.warning("%s: population not conserved (max deviation %.4g)", name, max_dev)
            ok = False
    if ok:
        logger.info("%s: result consistency check passed", name)
    return ok


def check_dataframe_integrity(df):
    """Return a list of integrity issues found in the cleaned raw data table."""
    issues = []
    required = ["date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered"]
    if df is None:
        return ["data frame is None"]
    for col in required:
        if col not in df.columns:
            issues.append(f"missing column '{col}'")
    if issues:
        return issues
    if df["date"].isna().any():
        issues.append("date column contains missing values")
    if df["date"].duplicated().any():
        issues.append("duplicate dates found")
    for col in required[1:]:
        values = df[col].to_numpy(dtype=float)
        if np.any(values < 0):
            issues.append(f"column '{col}' has negative values")
        if np.any(np.diff(values) < 0):
            issues.append(f"cumulative column '{col}' is not monotonic")
    if len(df) < 2:
        issues.append("fewer than two observations")
    return issues


def check_processed_frame(df, population):
    """Return a list of issues for the derived S, E, I, R daily table."""
    issues = []
    for col in ("S", "E", "I", "R"):
        if col not in df.columns:
            issues.append(f"processed table missing column {col}")
            continue
        values = df[col].to_numpy(dtype=float)
        if np.any(~np.isfinite(values)):
            issues.append(f"processed column {col} has non-finite values")
        if np.any(values < 0):
            issues.append(f"processed column {col} has negative values")
        if np.any(values > population * 1.0001):
            issues.append(f"processed column {col} exceeds population")
    return issues
