"""Input integrity, parameter validity and result consistency checks."""

from dataclasses import dataclass

import numpy as np

REQUIRED_COLUMNS = ("date", "cumulative_confirmed", "cumulative_deaths",
                    "cumulative_recovered")


@dataclass(frozen=True)
class ValidationRule:
    """Description of one validation rule applied by the program."""

    rule_name: str
    description: str


VALIDATION_RULES = (
    ValidationRule("input_integrity",
                   "required columns present, no empty table, no missing dates"),
    ValidationRule("parameter_validity",
                   "rates positive, probabilities within [0, 1]"),
    ValidationRule("result_consistency",
                   "compartments non-negative and total population conserved"),
    ValidationRule("cumulative_monotonicity",
                   "cumulative counts never decrease"),
)


def check_dataset_integrity(table):
    """Return a list of human-readable issues found in the standardised data."""
    if table is None:
        return ["no dataset loaded"]
    missing = [col for col in REQUIRED_COLUMNS if col not in table.columns]
    if missing:
        return [f"missing columns: {missing}"]
    issues = []
    if len(table) < 4:
        issues.append("fewer than 4 records available")
    if table["date"].isna().any():
        issues.append("date column contains missing values")
    if table["date"].duplicated().any():
        issues.append("duplicate dates found")
    for column in REQUIRED_COLUMNS[1:]:
        values = table[column].to_numpy(dtype=float)
        if np.isnan(values).any():
            issues.append(f"{column} contains missing values")
        if np.any(values < 0):
            issues.append(f"{column} contains negative values")
        if np.any(np.diff(values) < 0):
            issues.append(f"{column} is not monotonically non-decreasing")
    return issues


def check_parameter_validity(params, positive=(), unit_interval=()):
    """Return issues for parameters that must be positive or within [0, 1]."""
    issues = []
    for key in positive:
        value = params.get(key)
        if value is None or not np.isfinite(value) or value <= 0:
            issues.append(f"{key} must be a positive finite number, got {value}")
    for key in unit_interval:
        value = params.get(key)
        if value is None or not np.isfinite(value) or not 0 <= value <= 1:
            issues.append(f"{key} must lie in [0, 1], got {value}")
    return issues


def check_result_consistency(result, population, tolerance=1e-6,
                             keys=("S", "E", "I", "R")):
    """Check non-negativity, finiteness and conservation of the population."""
    issues = []
    arrays = {key: np.asarray(result[key], dtype=float)
              for key in keys if key in result}
    if not arrays:
        return ["no compartments to check"]
    for key, values in arrays.items():
        if not np.all(np.isfinite(values)):
            issues.append(f"{key} contains non-finite values")
        if np.any(values < -tolerance * population):
            issues.append(f"{key} contains negative values")
    total = sum(arrays.values())
    if np.max(np.abs(total - population)) > tolerance * population:
        issues.append("total population is not conserved")
    return issues


def clean_series(values):
    """Replace non-finite entries by linear interpolation and clip negatives."""
    arr = np.asarray(values, dtype=float).copy()
    bad = ~np.isfinite(arr)
    if bad.all():
        raise ValueError("series contains no finite values")
    if bad.any():
        idx = np.arange(arr.size)
        arr[bad] = np.interp(idx[bad], idx[~bad], arr[~bad])
    return np.clip(arr, 0.0, None)
