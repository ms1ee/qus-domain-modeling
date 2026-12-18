"""Input validation, result consistency checks and abnormal-value handling."""

import math
from dataclasses import dataclass

import numpy as np


@dataclass
class ValidationCheck:
    """Outcome of a single validation check."""

    checkType: str
    passed: bool
    message: str


def is_finite_number(value):
    """Return True when value is a finite real number (bools excluded)."""
    if isinstance(value, bool):
        return False
    if not isinstance(value, (int, float, np.integer, np.floating)):
        return False
    return math.isfinite(float(value))


def check_parameters(params, positive=(), non_negative=()):
    """Check parameter validity and return a ValidationCheck."""
    problems = []
    for name in positive:
        value = params.get(name)
        if not is_finite_number(value) or value <= 0:
            problems.append(f"{name} must be a positive finite number (got {value!r})")
    for name in non_negative:
        value = params.get(name)
        if not is_finite_number(value) or value < 0:
            problems.append(f"{name} must be a non-negative finite number (got {value!r})")
    if problems:
        return ValidationCheck("parameter_validity", False, "; ".join(problems))
    return ValidationCheck("parameter_validity", True, "all parameters valid")


def check_raw_table(table, required_columns):
    """Check input table integrity: presence of columns, emptiness and missing values."""
    if table is None or table.empty:
        return ValidationCheck("input_integrity", False, "input table is empty")
    missing = [col for col in required_columns if col not in table.columns]
    if missing:
        return ValidationCheck("input_integrity", False, f"missing columns: {missing}")
    na_count = int(table[list(required_columns)].isna().sum().sum())
    if na_count > 0:
        return ValidationCheck("input_integrity", True,
                               f"{na_count} missing values will be interpolated")
    return ValidationCheck("input_integrity", True, "input table complete")


def check_result_consistency(result, population, compartments):
    """Check that compartments are finite, non-negative and sum to the population."""
    arrays = [np.asarray(result[name], dtype=float) for name in compartments]
    if not all(np.all(np.isfinite(arr)) for arr in arrays):
        return ValidationCheck("result_consistency", False, "non-finite values found")
    if not all(np.min(arr) >= -1e-6 for arr in arrays):
        return ValidationCheck("result_consistency", False, "negative compartment values found")
    total = np.sum(arrays, axis=0)
    max_dev = float(np.max(np.abs(total - population)))
    tolerance = 1e-3 * max(float(population), 1.0)
    if max_dev > tolerance:
        return ValidationCheck("result_consistency", False,
                               f"compartment sum deviates from N by {max_dev:.4g}")
    return ValidationCheck("result_consistency", True,
                           f"compartments consistent (max deviation {max_dev:.3g})")


def handle_abnormal_values(values, fill_value=0.0):
    """Replace non-finite entries and clip negatives to zero.

    Returns (cleaned_array, number_of_corrected_entries).
    """
    arr = np.asarray(values, dtype=float).copy()
    bad = ~np.isfinite(arr)
    count = int(bad.sum())
    arr[bad] = fill_value
    negative = arr < 0
    count += int(negative.sum())
    arr[negative] = 0.0
    return arr, count
