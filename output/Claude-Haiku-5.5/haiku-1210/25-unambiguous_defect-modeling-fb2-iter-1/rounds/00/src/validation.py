"""Data validation: input integrity, parameter validity and result consistency."""

import math
from dataclasses import dataclass

import numpy as np


@dataclass
class ValidationCheck:
    """Outcome of one validation rule."""

    checkName: str
    passed: bool
    detail: str = ""


def check_data_integrity(shape, expected_shape, required_fields_found):
    """Check the input table shape and that the required fields were found."""
    shape_ok = tuple(shape) == tuple(expected_shape)
    detail = (f"shape={tuple(shape)}, expected={tuple(expected_shape)}, "
              f"required fields found={required_fields_found}")
    return ValidationCheck("input data integrity",
                           bool(shape_ok and required_fields_found), detail)


def check_parameter(name, value, lower=0.0, upper=math.inf):
    """Check that a model parameter is finite and inside [lower, upper]."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return ValidationCheck(f"parameter {name}", False, f"not a number: {value!r}")
    ok = math.isfinite(number) and lower <= number <= upper
    return ValidationCheck(f"parameter {name}", ok, f"value={number}, range=[{lower}, {upper}]")


def check_non_negative(name, values):
    """Check that all values are finite and non-negative."""
    arr = np.asarray(values, dtype=float)
    ok = bool(np.all(np.isfinite(arr)) and np.all(arr >= -1e-9))
    return ValidationCheck(name, ok, f"min={np.nanmin(arr):.4g}" if arr.size else "empty")


def check_mass(name, totals, expected, rel_tol=1e-6):
    """Check that a compartment sum equals the expected total at every time."""
    arr = np.asarray(totals, dtype=float)
    if arr.size == 0:
        return ValidationCheck(name, False, "empty series")
    rel_error = float(np.max(np.abs(arr - expected)) / expected)
    return ValidationCheck(name, rel_error <= rel_tol, f"max relative error={rel_error:.3e}")


def check_monotone(name, values):
    """Check that a cumulative series never decreases."""
    arr = np.asarray(values, dtype=float)
    ok = bool(np.all(np.diff(arr) >= -1e-9))
    return ValidationCheck(name, ok, "non-decreasing" if ok else "decreasing values found")
