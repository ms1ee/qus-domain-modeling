"""Data validation: input integrity checks, abnormal data handling and parameter checks."""

import numpy as np

REQUIRED_RAW_COLUMNS = (
    "date",
    "cumulative_confirmed",
    "cumulative_deaths",
    "cumulative_recovered",
)


def check_raw_table(table):
    """Return a list of human-readable integrity issues (an empty list means the table is valid)."""
    if table is None:
        return ["no data loaded"]
    issues = []
    for column in REQUIRED_RAW_COLUMNS:
        if column not in table.columns:
            issues.append(f"missing column '{column}'")
    if issues:
        return issues
    if len(table) < 2:
        issues.append("fewer than 2 records")
    if table["date"].duplicated().any():
        issues.append("duplicate dates found")
    for column in REQUIRED_RAW_COLUMNS[1:]:
        values = table[column].to_numpy(dtype=float)
        if np.isnan(values).any():
            issues.append(f"{column}: missing values")
        if (values < 0).any():
            issues.append(f"{column}: negative values")
        if np.any(np.diff(values) < 0):
            issues.append(f"{column}: cumulative counts decrease")
    return issues


def repair_cumulative_series(values):
    """Repair a cumulative series: fill non-finite values, clip negatives, enforce monotonicity.

    Returns a tuple (repaired_array, number_of_repairs).
    """
    arr = np.asarray(values, dtype=float).copy()
    repairs = 0
    invalid = ~np.isfinite(arr)
    if invalid.any():
        repairs += int(invalid.sum())
        good = ~invalid
        if good.any():
            idx = np.arange(arr.size)
            arr[invalid] = np.interp(idx[invalid], idx[good], arr[good])
        else:
            arr[:] = 0.0
    negative = arr < 0
    if negative.any():
        repairs += int(negative.sum())
        arr = np.clip(arr, 0.0, None)
    monotone = np.maximum.accumulate(arr)
    repairs += int(np.count_nonzero(monotone != arr))
    return monotone, repairs


def validate_fraction(name, value):
    """Return ``value`` as float if it lies in [0, 1], otherwise raise ValueError."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not 0.0 <= number <= 1.0:
        raise ValueError(f"{name} must lie in [0, 1], got {value!r}")
    return number
