"""Validation helpers: input integrity, parameter validity and result consistency."""

import math

import numpy as np

CUMULATIVE_COLUMNS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
POSITIVE_KEYS = {"N", "days", "dt", "grid_size", "num_individuals", "transmission_distance"}
NON_NEGATIVE_KEYS = {
    "beta", "r", "gamma", "sigma", "sigma_rate", "q", "deltaI", "gammaI",
    "lambda_val", "deltaH", "alpha", "v1", "v2", "isolation_duration",
}


def check_raw_integrity(df):
    """Return a list of human-readable integrity issues found in the raw table."""
    if df is None or len(df) == 0:
        return ["raw data table is empty"]
    issues = []
    duplicates = int(df["date"].duplicated().sum())
    if duplicates:
        issues.append(f"{duplicates} duplicated dates found")
    for column in CUMULATIVE_COLUMNS:
        values = df[column].to_numpy(dtype=float)
        if np.any(values < 0):
            issues.append(f"{column}: negative values found")
        decreases = int(np.sum(np.diff(values) < 0))
        if decreases:
            issues.append(f"{column}: {decreases} decreases in a cumulative series "
                          "(smoothed with a running maximum)")
    return issues


def check_parameter_sections(params):
    """Check configuration sections for finiteness, sign and positivity."""
    issues = []
    for section, values in params.items():
        if not isinstance(values, dict):
            issues.append(f"section {section!r} is not an object")
            continue
        for key, value in values.items():
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                continue
            if not math.isfinite(value):
                issues.append(f"{section}.{key} is not finite")
            elif key in POSITIVE_KEYS and value <= 0:
                issues.append(f"{section}.{key} must be positive, got {value}")
            elif key in NON_NEGATIVE_KEYS and value < 0:
                issues.append(f"{section}.{key} must be non-negative, got {value}")
    return issues


def check_compartment_consistency(comp, population):
    """Check that S+E+I+R stays close to N and no compartment is negative."""
    issues = []
    total = comp[["S", "E", "I", "R"]].sum(axis=1).to_numpy(dtype=float)
    deviation = float(np.max(np.abs(total - population)))
    if deviation > 1e-6 * population:
        issues.append(f"S+E+I+R deviates from N by up to {deviation:.1f}")
    for column in ("S", "E", "I", "R"):
        values = comp[column].to_numpy(dtype=float)
        if not np.all(np.isfinite(values)):
            issues.append(f"{column} contains non-finite values")
        elif np.any(values < 0):
            issues.append(f"{column} contains negative values")
    return issues
