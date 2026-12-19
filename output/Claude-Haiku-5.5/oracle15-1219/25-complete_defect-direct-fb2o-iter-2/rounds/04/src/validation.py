"""Data validation helpers: input integrity, result consistency and abnormal value handling."""

import logging

import numpy as np

logger = logging.getLogger(__name__)

CUMULATIVE_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")


def check_raw_table(table):
    """Check the integrity of the cleaned raw epidemic table.

    Returns:
        list[str]: human-readable descriptions of detected issues (empty if none).
    """
    issues = []
    if table is None or len(table) == 0:
        issues.append("table is empty")
        return issues
    for field in CUMULATIVE_FIELDS:
        if field not in table.columns:
            issues.append(f"missing column '{field}'")
            continue
        if table[field].isna().any():
            issues.append(f"column '{field}' still contains missing values")
        decreasing = table[field].diff().dropna() < 0
        if decreasing.any():
            issues.append(f"cumulative column '{field}' decreases on {int(decreasing.sum())} day(s)")
    if "date" in table.columns and table["date"].duplicated().any():
        issues.append("duplicated dates detected")
    return issues


def check_compartment_consistency(compartments, population, rel_tol=1e-6):
    """Check that S + E + I + R equals the population on every day.

    Returns:
        tuple[bool, float]: (is_consistent, maximum relative deviation).
    """
    if population <= 0:
        raise ValueError("population must be positive")
    total = compartments[["S", "E", "I", "R"]].sum(axis=1).to_numpy(dtype=float)
    deviation = float(np.max(np.abs(total - population)) / population)
    consistent = deviation <= rel_tol
    if not consistent:
        logger.warning("Compartment totals deviate from population by %.3g", deviation)
    return consistent, deviation


def check_result_arrays(result, keys):
    """Check that the given result arrays are finite and non-negative.

    Returns:
        bool: True when all checks pass.
    """
    ok = True
    for key in keys:
        values = np.asarray(result[key], dtype=float)
        if not np.all(np.isfinite(values)):
            logger.error("Result '%s' contains non-finite values", key)
            ok = False
        if np.any(values < -1e-8):
            logger.error("Result '%s' contains negative values", key)
            ok = False
    return ok


def clean_numeric_series(series):
    """Replace invalid numbers (negative or infinite) with NaN and interpolate gaps.

    Returns:
        pandas.Series: cleaned series (may still contain NaN if no valid values exist).
    """
    import pandas as pd

    values = pd.to_numeric(series, errors="coerce").astype(float)
    values = values.replace([np.inf, -np.inf], np.nan)
    values[values < 0] = np.nan
    if values.isna().all():
        return values
    return values.interpolate(limit_direction="both")
