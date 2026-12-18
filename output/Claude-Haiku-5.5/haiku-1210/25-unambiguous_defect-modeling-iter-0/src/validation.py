"""Input data integrity, parameter validity and result consistency checks."""

import math
from dataclasses import dataclass

import numpy as np


@dataclass
class ValidationResult:
    """Outcome of a single validation check."""

    check_name: str
    passed: bool
    message: str


def check_data_integrity(table, required_columns=("date", "cumulative_confirmed")):
    """Check a standardised epidemic table for structural and logical problems."""
    if table is None or len(table) == 0:
        return [ValidationResult("non_empty_table", False, "table has no rows")]
    results = [ValidationResult("non_empty_table", True, f"{len(table)} rows")]
    missing = [column for column in required_columns if column not in table.columns]
    results.append(ValidationResult(
        "required_columns", not missing,
        "all required columns present" if not missing else f"missing: {missing}"))
    if "date" in table.columns:
        duplicates = int(table["date"].duplicated().sum())
        results.append(ValidationResult("unique_dates", duplicates == 0,
                                        f"{duplicates} duplicated dates"))
    for column in ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered"):
        if column not in table.columns:
            continue
        values = table[column].to_numpy(dtype=float)
        negatives = int(np.sum(values < 0))
        decreases = int(np.sum(np.diff(values) < 0))
        results.append(ValidationResult(f"non_negative_{column}", negatives == 0,
                                        f"{negatives} negative values"))
        results.append(ValidationResult(f"monotonic_{column}", decreases == 0,
                                        f"{decreases} decreasing steps"))
    return results


def check_parameter_validity(params, bounds):
    """Check that each parameter is finite and within its (low, high) bounds.

    bounds maps parameter name -> (low, high); None means unbounded on that side.
    """
    results = []
    for name, (low, high) in bounds.items():
        if name not in params:
            results.append(ValidationResult(f"parameter_{name}", False, "not supplied"))
            continue
        value = params[name]
        ok = isinstance(value, (int, float)) and math.isfinite(value)
        message = f"{name}={value}"
        if ok and low is not None and value < low:
            ok, message = False, f"{name}={value} below {low}"
        if ok and high is not None and value > high:
            ok, message = False, f"{name}={value} above {high}"
        results.append(ValidationResult(f"parameter_{name}", ok, message))
    return results


def check_result_consistency(result, population, keys=("S", "E", "I", "R"), rel_tol=1e-3):
    """Check compartment outputs for finiteness, non-negativity and mass conservation."""
    arrays = [np.asarray(result[key], dtype=float) for key in keys if key in result]
    if not arrays:
        return [ValidationResult("result_present", False, "no compartments in result")]
    finite = all(np.all(np.isfinite(array)) for array in arrays)
    nonnegative = all(np.all(array >= -1e-9) for array in arrays)
    total = np.sum(arrays, axis=0)
    error = float(np.max(np.abs(total - population)) / population)
    return [
        ValidationResult("finite_values", finite, "all values finite" if finite
                         else "non-finite values found"),
        ValidationResult("non_negative_compartments", nonnegative,
                         "no negative compartments" if nonnegative
                         else "negative compartment values found"),
        ValidationResult("mass_conservation", error <= rel_tol,
                         f"maximum relative deviation {error:.2e}"),
    ]


def all_passed(results):
    """Return True when every check in results passed."""
    return all(result.passed for result in results)


def format_results(results):
    """Return human-readable lines for a list of ValidationResult objects."""
    return [f"[{'PASS' if r.passed else 'FAIL'}] {r.check_name}: {r.message}"
            for r in results]
