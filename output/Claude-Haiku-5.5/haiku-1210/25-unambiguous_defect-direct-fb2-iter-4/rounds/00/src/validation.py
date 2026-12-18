"""Validation helpers for raw data, parameters and model results."""

import logging

import numpy as np

logger = logging.getLogger(__name__)

STATE_KEYS = ("S", "E", "I", "Sq", "Eq", "H", "R")


def check_raw_table(frame, expected_rows=None):
    """Input integrity checks on the loaded raw table. Returns a list of issues."""
    issues = []
    if frame is None or len(frame) == 0:
        return ["raw table is empty"]
    for col in ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered"):
        if col not in frame.columns:
            issues.append(f"missing column {col}")
    if "date" in frame.columns and frame["date"].duplicated().any():
        issues.append("duplicated dates present")
    if expected_rows is not None and len(frame) != expected_rows:
        issues.append(f"expected {expected_rows} rows, found {len(frame)}")
    return issues


def check_finite_non_negative(series):
    """Check that every array in ``series`` (except 'time') is finite and non-negative."""
    issues = []
    for key, values in series.items():
        if key == "time":
            continue
        arr = np.asarray(values, dtype=float)
        if not np.all(np.isfinite(arr)):
            issues.append(f"{key} contains non-finite values")
        elif np.any(arr < -1e-9):
            issues.append(f"{key} contains negative values")
    return issues


def check_population_conservation(series, population, tolerance=1e-3):
    """Check that the sum of all compartments equals the population."""
    keys = [k for k in STATE_KEYS if k in series]
    if not keys or population <= 0:
        return ["no compartments available for conservation check"]
    total = sum(np.asarray(series[k], dtype=float) for k in keys)
    deviation = float(np.max(np.abs(total - population))) / population
    if deviation > tolerance:
        return [f"population not conserved: max relative deviation {deviation:.2e}"]
    return []


def check_compartment_frame(frame, population, tolerance=0.01):
    """Check a daily S/E/I/R DataFrame for finiteness, sign and total population."""
    missing = [c for c in ("S", "E", "I", "R") if c not in frame.columns]
    if missing:
        return [f"missing compartments: {missing}"]
    values = frame[["S", "E", "I", "R"]].to_numpy(dtype=float)
    issues = []
    if not np.all(np.isfinite(values)):
        issues.append("non-finite compartment values")
    if np.any(values < 0):
        issues.append("negative compartment values")
    deviation = float(np.max(np.abs(values.sum(axis=1) - population))) / population
    if deviation > tolerance:
        issues.append(f"S+E+I+R deviates from population by {deviation:.2e} (relative)")
    return issues


def check_parameters_positive(params):
    """Check that all numeric values in a dict are finite and non-negative."""
    issues = []
    for name, value in params.items():
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if not np.isfinite(value) or value < 0:
                issues.append(f"parameter {name} invalid: {value}")
    return issues


def log_issues(issues, context):
    """Log each issue as a warning. Returns True when there are no issues."""
    for issue in issues:
        logger.warning("%s: %s", context, issue)
    return not issues
