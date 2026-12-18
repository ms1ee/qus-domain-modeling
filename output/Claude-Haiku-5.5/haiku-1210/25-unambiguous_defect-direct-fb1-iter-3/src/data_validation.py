"""Data integrity, parameter validity, result consistency and abnormal data handling.

Implements the validation requirements of PRD section 2.6.
"""

import numpy as np
import pandas as pd

from config import EXPECTED_RAW_ROWS

REQUIRED_COLUMNS = ("date", "cumulative_confirmed",
                    "cumulative_deaths", "cumulative_recovered")
STATE_KEYS = ("S", "E", "I", "R", "Sq", "Eq", "H")


def validate_raw_table(table, expected_rows=EXPECTED_RAW_ROWS):
    """Return a list of human-readable integrity issues for the raw table."""
    if table is None:
        return ["no table loaded"]
    issues = []
    if len(table) != expected_rows:
        issues.append(f"row count {len(table)} differs from expected {expected_rows}")
    missing = [col for col in REQUIRED_COLUMNS if col not in table.columns]
    if missing:
        issues.append(f"missing columns: {missing}")
        return issues

    bad_dates = int(table["date"].isna().sum())
    if bad_dates:
        issues.append(f"{bad_dates} rows have invalid dates")
    if table["date"].duplicated().any():
        issues.append("duplicate dates found")

    for col in REQUIRED_COLUMNS[1:]:
        values = pd.to_numeric(table[col], errors="coerce")
        n_nan = int(values.isna().sum())
        if n_nan:
            issues.append(f"{n_nan} non-numeric values in '{col}'")
        n_neg = int((values < 0).sum())
        if n_neg:
            issues.append(f"{n_neg} negative values in '{col}'")
        n_drop = int((values.diff() < 0).sum())
        if n_drop:
            issues.append(f"'{col}' decreases on {n_drop} day(s); a running "
                          "maximum is applied")

    confirmed = pd.to_numeric(table["cumulative_confirmed"], errors="coerce")
    removed = (pd.to_numeric(table["cumulative_deaths"], errors="coerce")
               + pd.to_numeric(table["cumulative_recovered"], errors="coerce"))
    excess = int((removed > confirmed).sum())
    if excess:
        issues.append(f"{excess} day(s) where deaths + recoveries exceed confirmed cases")
    return issues


def check_parameter_values(params):
    """Return issues for non-finite or negative parameter values."""
    issues = []
    for name, value in params.items():
        try:
            number = float(value)
        except (TypeError, ValueError):
            issues.append(f"parameter {name} is not numeric: {value!r}")
            continue
        if not np.isfinite(number):
            issues.append(f"parameter {name} is not finite")
        elif number < 0:
            issues.append(f"parameter {name} is negative: {number}")
    return issues


def check_simulation_consistency(result, population, tolerance=1e-6):
    """Check that trajectories are finite, non-negative and conserve population."""
    issues = []
    keys = [key for key in STATE_KEYS if key in result]
    for key in keys:
        values = np.asarray(result[key], dtype=float)
        if not np.all(np.isfinite(values)):
            issues.append(f"{key} contains non-finite values")
        elif values.min() < -1e-8:
            issues.append(f"{key} has negative values (min {values.min():.3g})")
    if "S" in keys and "I" in keys and keys:
        total = sum(np.asarray(result[key], dtype=float) for key in keys)
        drift = float(np.max(np.abs(total - population)))
        if drift > tolerance * population:
            issues.append(f"population not conserved (max drift {drift:.3g})")
    return issues


def clean_abnormal_values(table):
    """Replace infinities, interpolate missing numbers and clip negatives to 0."""
    cleaned = table.copy()
    for col in cleaned.columns:
        if col == "date":
            continue
        values = pd.to_numeric(cleaned[col], errors="coerce")
        values = values.replace([np.inf, -np.inf], np.nan)
        values = values.interpolate(limit_direction="both").fillna(0.0)
        cleaned[col] = values.clip(lower=0.0)
    return cleaned
