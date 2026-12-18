"""Data integrity checks and result consistency checks used by the pipeline."""

import math

import numpy as np

CUMULATIVE_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")


def check_data_integrity(table):
    """Return a list of human-readable integrity issues for a cleaned table.

    An empty list means the table passed all checks.
    """
    issues = []
    if table is None or len(table) == 0:
        return ["table is empty"]

    for column in CUMULATIVE_FIELDS:
        if column not in table.columns:
            issues.append(f"missing column '{column}'")
            continue
        values = table[column].to_numpy(dtype=float)
        n_nan = int(np.isnan(values).sum())
        n_neg = int(np.sum(values < 0))
        n_dec = int(np.sum(np.diff(values) < 0))
        if n_nan:
            issues.append(f"{column}: {n_nan} missing values")
        if n_neg:
            issues.append(f"{column}: {n_neg} negative values")
        if n_dec:
            issues.append(f"{column}: {n_dec} decreases in a cumulative series")

    if "date" in table.columns:
        if table["date"].duplicated().any():
            issues.append("date: duplicated dates present")
        if not table["date"].is_monotonic_increasing:
            issues.append("date: dates are not sorted")
    return issues


def check_result_consistency(arrays, population, rel_tol=1e-6):
    """Check compartment arrays for finiteness, non-negativity and mass conservation.

    Parameters
    ----------
    arrays : dict
        Mapping of compartment name ("S", "E", "I", "R", ...) to numpy arrays.
        Only the keys "S", "E", "I", "R" are used for the sum check.
    population : float
        Total population N that the compartments must add up to.
    rel_tol : float
        Allowed relative deviation of the total from N.
    """
    issues = []
    for name, values in arrays.items():
        arr = np.asarray(values, dtype=float)
        if not np.all(np.isfinite(arr)):
            issues.append(f"{name}: non-finite values detected")
        if np.any(arr < -rel_tol * population):
            issues.append(f"{name}: negative values detected")

    compartments = [np.asarray(arrays[k], dtype=float) for k in ("S", "E", "I", "R") if k in arrays]
    if compartments:
        total = np.sum(compartments, axis=0)
        deviation = float(np.max(np.abs(total - population))) / float(population)
        if not math.isfinite(deviation) or deviation > rel_tol:
            issues.append(f"population not conserved: max relative deviation {deviation:.3e}")
    return issues
