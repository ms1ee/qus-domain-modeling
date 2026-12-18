"""Data integrity, parameter validity and result consistency checks."""

import logging

import numpy as np

logger = logging.getLogger(__name__)

CUMULATIVE_COLUMNS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")


def check_raw_table(df):
    """Integrity checks on the cleaned raw case table. Returns a list of issues."""
    if df is None or df.empty:
        return ["table is empty"]
    issues = []
    required = ("date",) + CUMULATIVE_COLUMNS
    for col in required:
        if col not in df.columns:
            issues.append(f"missing column {col}")
    if issues:
        return issues
    if df["date"].duplicated().any():
        issues.append("duplicate dates present")
    for col in CUMULATIVE_COLUMNS:
        if (df[col] < 0).any():
            issues.append(f"negative values in {col}")
        if (df[col].diff().dropna() < 0).any():
            issues.append(f"{col} is not non-decreasing")
    removed = df["cumulative_deaths"] + df["cumulative_recovered"]
    if (removed > df["cumulative_confirmed"]).any():
        issues.append("deaths + recovered exceed confirmed cases on some dates")
    return issues


def check_conservation(arrays, keys, population, tol=1e-6):
    """Check that the sum of the given compartments equals the population.

    Returns (ok, max_absolute_error).
    """
    total = sum(np.asarray(arrays[k], dtype=float) for k in keys)
    max_err = float(np.max(np.abs(total - population)))
    return max_err <= tol * population, max_err


def check_nonnegative(arrays, tol=1e-9):
    """Names of arrays containing values below -tol."""
    return [name for name, values in arrays.items()
            if np.any(np.asarray(values, dtype=float) < -tol)]


def check_finite(arrays):
    """Names of arrays containing NaN or infinite values."""
    return [name for name, values in arrays.items()
            if not np.all(np.isfinite(np.asarray(values, dtype=float)))]


def check_model_outputs(arrays, keys, population=None):
    """Consistency checks for a model run. Returns a list of issue strings."""
    issues = []
    numeric = {k: arrays[k] for k in keys}
    for name in check_finite(numeric):
        issues.append(f"non-finite values in {name}")
    for name in check_nonnegative(numeric):
        issues.append(f"negative values in {name}")
    if population is not None:
        ok, err = check_conservation(arrays, keys, population)
        if not ok:
            issues.append(f"population not conserved (max error {err:.4g})")
    return issues


def report_issues(label, issues):
    """Log the result of a check block and return the issues list."""
    if issues:
        logger.warning("%s: %d issue(s): %s", label, len(issues), "; ".join(issues))
    else:
        logger.info("%s: all consistency checks passed", label)
    return issues
