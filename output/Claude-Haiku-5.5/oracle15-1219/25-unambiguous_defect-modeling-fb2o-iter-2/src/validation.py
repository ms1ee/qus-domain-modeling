"""Validation utilities: input data integrity, parameter validity, result consistency
and abnormal-value handling."""

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

REQUIRED_COLUMNS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")


@dataclass
class ValidationResult:
    """Outcome of a single validation check."""
    check_type: str
    passed: bool
    message: str


def check_dataset_integrity(df):
    """Integrity checks on the processed epidemic table; returns a list of ValidationResult."""
    if df is None:
        return [ValidationResult("dataset_integrity", False, "no dataset loaded")]
    results = []
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    results.append(ValidationResult(
        "column_presence", not missing,
        "all required columns present" if not missing else f"missing columns: {missing}"))
    if missing:
        return results
    numeric = list(REQUIRED_COLUMNS[1:])
    n_nan = int(df[numeric].isna().sum().sum())
    results.append(ValidationResult("missing_values", n_nan == 0, f"{n_nan} missing numeric values"))
    n_dup = int(df["date"].duplicated().sum())
    results.append(ValidationResult("duplicate_dates", n_dup == 0, f"{n_dup} duplicated dates"))
    n_neg = int((df[numeric] < 0).sum().sum())
    results.append(ValidationResult("non_negative_counts", n_neg == 0,
                                    f"{n_neg} negative count values"))
    n_decr = int((df["cumulative_confirmed"].diff() < 0).sum())
    results.append(ValidationResult("cumulative_monotonic", n_decr == 0,
                                    f"{n_decr} decreases in cumulative confirmed cases"))
    inconsistent = int(((df["cumulative_deaths"] + df["cumulative_recovered"])
                        > df["cumulative_confirmed"]).sum())
    results.append(ValidationResult("outcome_consistency", inconsistent == 0,
                                    f"{inconsistent} days with deaths+recovered > confirmed"))
    results.append(ValidationResult("row_count", len(df) > 0, f"{len(df)} rows"))
    return results


def check_parameter_validity(name, value, minimum=None, maximum=None, strict=False):
    """Check a single parameter is finite and inside the allowed range."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return ValidationResult("parameter_validity", False, f"{name}: not a number ({value!r})")
    if not math.isfinite(number):
        return ValidationResult("parameter_validity", False, f"{name}: not finite")
    if minimum is not None and ((number <= minimum) if strict else (number < minimum)):
        op = ">" if strict else ">="
        return ValidationResult("parameter_validity", False,
                                f"{name}={number} violates {op} {minimum}")
    if maximum is not None and number > maximum:
        return ValidationResult("parameter_validity", False, f"{name}={number} > {maximum}")
    return ValidationResult("parameter_validity", True, f"{name}={number} is valid")


def validate_settings(settings):
    """Check the key model parameters of a configuration dictionary."""
    checks = [
        ("si.beta", settings["si"]["beta"], 0, None, False),
        ("sir.beta", settings["sir"]["beta"], 0, None, False),
        ("sir.gamma", settings["sir"]["gamma"], 0, None, True),
        ("seir.sigma", settings["seir"]["sigma"], 0, None, True),
        ("seir.gamma", settings["seir"]["gamma"], 0, None, True),
        ("isolation_seir.q", settings["isolation_seir"]["q"], 0, None, False),
        ("spatial.beta", settings["spatial"]["beta"], 0, 1, False),
        ("spatial.grid_size", settings["spatial"]["grid_size"], 1, None, False),
    ]
    return [check_parameter_validity(*c) for c in checks]


def check_result_consistency(result, population, rel_tol=1e-3):
    """Check that compartments are non-negative and sum to the population."""
    keys = [k for k in ("S", "E", "I", "R") if k in result]
    if not keys:
        return ValidationResult("result_consistency", False, "no compartments in result")
    total = np.sum([np.asarray(result[k], dtype=float) for k in keys], axis=0)
    max_dev = float(np.max(np.abs(total - population)) / population)
    nonneg = all(float(np.min(result[k])) >= -1e-9 for k in keys)
    passed = max_dev <= rel_tol and nonneg
    return ValidationResult("result_consistency", passed,
                            f"max relative deviation of population sum = {max_dev:.2e}; "
                            f"non-negative = {nonneg}")


def sanitize_series(values, name):
    """Replace non-finite values by the previous valid value and clip negatives to zero.

    Returns (clean_array, ValidationResult).
    """
    arr = np.asarray(values, dtype=float).copy()
    bad = ~np.isfinite(arr)
    n_bad = int(bad.sum())
    if n_bad:
        arr[bad] = np.nan
        arr = pd.Series(arr).ffill().fillna(0.0).to_numpy()
    n_neg = int((arr < 0).sum())
    arr = np.clip(arr, 0.0, None)
    passed = n_bad == 0 and n_neg == 0
    message = f"{name}: {n_bad} non-finite values replaced, {n_neg} negative values clipped"
    return arr, ValidationResult("abnormal_data", passed, message)
