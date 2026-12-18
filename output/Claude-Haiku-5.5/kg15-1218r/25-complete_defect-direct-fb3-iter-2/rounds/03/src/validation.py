"""Input integrity, parameter validity and result consistency checks."""

from collections.abc import Mapping
from numbers import Real

import numpy as np
import pandas as pd

REQUIRED_RAW_COLUMNS = ("date", "cumulative_confirmed", "cumulative_deaths",
                        "cumulative_recovered")


def check_table_integrity(table):
    """Return a list of problems found in the standardised raw table (empty if none)."""
    if not isinstance(table, pd.DataFrame):
        return ["Input table is not a pandas DataFrame"]
    messages = []
    missing = [c for c in REQUIRED_RAW_COLUMNS if c not in table.columns]
    if missing:
        return [f"Missing columns: {missing}"]
    if table.empty:
        return ["Input table is empty"]
    numeric = list(REQUIRED_RAW_COLUMNS[1:])
    nan_count = int(table[numeric].isna().sum().sum())
    if nan_count:
        messages.append(f"{nan_count} missing numeric values")
    for column in numeric:
        if (table[column] < 0).any():
            messages.append(f"Negative values in {column}")
        if not table[column].is_monotonic_increasing:
            messages.append(f"{column} is not non-decreasing")
    if not table["date"].is_monotonic_increasing:
        messages.append("Dates are not sorted")
    return messages


def check_compartments(compartments, population, tolerance=1e-6):
    """Check non-negativity, finiteness and S+E+I+R = N on every day."""
    messages = []
    values = {}
    for key in ("S", "E", "I", "R"):
        values[key] = compartments[key].to_numpy(dtype=float)
        if not np.all(np.isfinite(values[key])):
            messages.append(f"Non-finite values in {key}")
        if np.any(values[key] < 0):
            messages.append(f"Negative values in {key}")
    total = sum(values.values())
    deviation = float(np.max(np.abs(total - population)) / population)
    if deviation > tolerance:
        messages.append(f"S+E+I+R deviates from N by a relative {deviation:.2e}")
    if not messages:
        messages.append("Compartment consistency check passed (S+E+I+R = N).")
    return messages


def check_parameter_values(section_name, params):
    """Raise ValueError if a configuration section contains non-numeric or non-finite values."""
    if not isinstance(params, Mapping):
        raise ValueError(f"Section '{section_name}' must be a JSON object")
    for key, value in params.items():
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, Real):
            raise ValueError(f"{section_name}.{key} must be numeric, got {value!r}")
        if not np.isfinite(float(value)):
            raise ValueError(f"{section_name}.{key} must be finite")


def check_result_arrays(result, keys):
    """Return messages for missing or non-finite arrays in a simulation result."""
    messages = []
    for key in keys:
        if key not in result:
            messages.append(f"Missing result key {key}")
        elif not np.all(np.isfinite(np.asarray(result[key], dtype=float))):
            messages.append(f"Non-finite values in result {key}")
    return messages
