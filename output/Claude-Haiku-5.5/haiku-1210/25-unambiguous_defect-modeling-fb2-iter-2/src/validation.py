"""Input integrity, parameter validity, result consistency and abnormal data handling."""

import math
import numbers
import os
from dataclasses import dataclass

import numpy as np


@dataclass
class ValidationResult:
    """Outcome of one validation check."""

    check_type: str
    passed: bool
    message: str


def check_input_file(path):
    """Check that an input file exists."""
    exists = bool(path) and os.path.isfile(path)
    message = f"{path} found" if exists else f"{path} not found"
    return ValidationResult("input_file", exists, message)


def check_raw_table(frame, required_columns=("date", "cumulative_confirmed")):
    """Input integrity check on the standardized raw table."""
    if frame is None:
        return ValidationResult("input_integrity", False, "no raw table loaded")
    missing = [c for c in required_columns if c not in frame.columns]
    if missing:
        return ValidationResult("input_integrity", False, f"missing columns: {missing}")
    if frame.empty:
        return ValidationResult("input_integrity", False, "raw table is empty")
    if frame["date"].isna().any():
        return ValidationResult("input_integrity", False, "invalid dates present")
    confirmed = frame["cumulative_confirmed"].to_numpy(dtype=float)
    monotone = bool(np.all(np.diff(confirmed) >= 0))
    return ValidationResult(
        "input_integrity", monotone,
        f"{len(frame)} rows; cumulative confirmed series "
        f"{'is' if monotone else 'is not'} non-decreasing",
    )


def check_parameters(params, bounds):
    """Check that numeric parameters lie within closed intervals.

    Args:
        params: dict of parameter values.
        bounds: dict of name -> (low, high).

    Returns:
        list of ValidationResult, one per bounded parameter.
    """
    results = []
    for name, (low, high) in bounds.items():
        value = params.get(name)
        valid = (isinstance(value, numbers.Real) and math.isfinite(value)
                 and low <= value <= high)
        results.append(ValidationResult(
            "parameter_validity", bool(valid),
            f"{name}={value} {'within' if valid else 'outside'} [{low}, {high}]",
        ))
    return results


def check_daily_consistency(daily, population, tolerance=1e-6):
    """Check that S + E + I + R equals the population and no value is negative."""
    states = daily[["S", "E", "I", "R"]].to_numpy(dtype=float)
    non_negative = bool(np.all(states >= 0))
    deviation = float(np.max(np.abs(states.sum(axis=1) - population))) / population
    passed = non_negative and deviation <= tolerance
    return ValidationResult(
        "result_consistency", passed,
        f"non-negative={non_negative}, max relative deviation of S+E+I+R from N={deviation:.3g}",
    )


def check_result_consistency(result, population, tolerance=1e-6):
    """Check model output: non-negativity and conservation of the population."""
    states = [key for key in ("S", "E", "I", "R", "Sq", "Eq", "H") if key in result]
    arrays = np.vstack([np.asarray(result[key], dtype=float) for key in states])
    non_negative = bool(np.all(arrays >= -1e-9))
    deviation = float(np.max(np.abs(arrays.sum(axis=0) - population))) / population
    passed = non_negative and deviation <= tolerance
    return ValidationResult(
        "result_consistency", passed,
        f"states={states}, non-negative={non_negative}, max relative deviation={deviation:.3g}",
    )


def sanitize_series(values):
    """Replace NaN/inf with 0 and clip negative values to 0.

    Returns:
        (clean_array, number_of_corrected_values)
    """
    arr = np.asarray(values, dtype=float).copy()
    bad = ~np.isfinite(arr)
    n_bad = int(bad.sum())
    arr[bad] = 0.0
    negative = arr < 0
    n_negative = int(negative.sum())
    arr[negative] = 0.0
    return arr, n_bad + n_negative


def format_validation(result):
    """Format a ValidationResult as one report line."""
    status = "PASS" if result.passed else "FAIL"
    return f"[{status}] {result.check_type}: {result.message}"
