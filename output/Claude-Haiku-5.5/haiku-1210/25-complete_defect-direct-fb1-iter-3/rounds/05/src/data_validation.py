"""Data validation: input integrity, parameter validity and result consistency checks."""

import math

import numpy as np
import pandas as pd

REQUIRED_RAW_COLUMNS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")


def check_raw_integrity(df):
    """Return a list of human-readable integrity problems in a raw table."""
    if df is None:
        return ["no data loaded"]
    missing = [col for col in REQUIRED_RAW_COLUMNS if col not in df.columns]
    if missing:
        return [f"missing columns: {missing}"]
    if df.empty:
        return ["table is empty"]

    issues = []
    duplicates = int(df["date"].duplicated().sum())
    if duplicates:
        issues.append(f"{duplicates} duplicate dates")
    for col in REQUIRED_RAW_COLUMNS[1:]:
        values = pd.to_numeric(df[col], errors="coerce")
        nan_count = int(values.isna().sum())
        if nan_count:
            issues.append(f"{col}: {nan_count} missing or non-numeric values")
        negative = int((values < 0).sum())
        if negative:
            issues.append(f"{col}: {negative} negative values")
        decreasing = int((values.diff() < 0).sum())
        if decreasing:
            issues.append(f"{col}: {decreasing} decreases in a cumulative series")
    return issues


def check_parameter_validity(params, bounds):
    """Raise ValueError if any parameter is non-finite or outside its bounds.

    bounds maps parameter names to (low, high) tuples.
    """
    for name, value in params.items():
        low, high = bounds.get(name, (-math.inf, math.inf))
        if not math.isfinite(float(value)) or value < low or value > high:
            raise ValueError(f"parameter {name}={value} outside [{low}, {high}]")
    return True


def check_result_consistency(arrays, population, tolerance=1e-6):
    """Check that compartments are non-negative and sum to the population.

    arrays: dict mapping compartment names to equally long arrays.
    Returns a list of issues (empty if consistent).
    """
    issues = []
    values = [np.asarray(v, dtype=float) for v in arrays.values()]
    if not values:
        return ["no compartments supplied"]
    total = np.sum(values, axis=0)
    if not np.all(np.isfinite(total)):
        issues.append("non-finite values in compartments")
        return issues
    deviation = float(np.max(np.abs(total - population))) / float(population)
    if deviation > tolerance:
        issues.append(f"compartments deviate from population by relative {deviation:.3e}")
    for name, arr in arrays.items():
        minimum = float(np.min(arr))
        if minimum < -tolerance * population:
            issues.append(f"{name} has negative values (min {minimum:.3f})")
    return issues
