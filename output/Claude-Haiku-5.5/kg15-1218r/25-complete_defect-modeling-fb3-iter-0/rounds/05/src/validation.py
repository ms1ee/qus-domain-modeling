"""Data integrity, parameter validity and result consistency checks."""

import os
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from data_processing import KEY_FIELDS

RATE_KEYS = {
    "beta", "gamma", "sigma", "r", "q", "deltaI", "gammaI", "lambda_val",
    "deltaH", "alpha", "sigma_rate", "v1", "v2", "isolation_duration",
    "latent_infectiousness",
}


@dataclass
class ValidationResult:
    """Outcome of a validation run."""

    is_valid: bool = True
    error_messages: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    def add_error(self, message):
        self.is_valid = False
        self.error_messages.append(message)

    def add_warning(self, message):
        self.warnings.append(message)


def validate_excel_file(path, expected_rows=77, expected_columns=10):
    """Check the shape and completeness of the raw Excel file (warnings only)."""
    result = ValidationResult()
    if not os.path.isfile(path):
        result.add_error(f"raw data file not found: {path}")
        return result
    try:
        frame = pd.read_excel(path, engine="openpyxl")
    except Exception as exc:  # pylint: disable=broad-except
        result.add_error(f"cannot read Excel file: {exc}")
        return result
    if frame.shape[0] != expected_rows:
        result.add_warning(f"expected {expected_rows} rows, found {frame.shape[0]}")
    if frame.shape[1] != expected_columns:
        result.add_warning(f"expected {expected_columns} columns, found {frame.shape[1]}")
    missing = int(frame.isna().sum().sum())
    if missing:
        result.add_warning(f"{missing} empty cells in the raw data")
    return result


def validate_key_table(table):
    """Check the cleaned key-field table produced by DataProcessor."""
    result = ValidationResult()
    if table is None:
        result.add_error("no data table loaded")
        return result
    missing = [name for name in KEY_FIELDS if name not in table.columns]
    if missing:
        result.add_error(f"missing columns: {missing}")
        return result
    if table.empty:
        result.add_error("data table is empty")
        return result
    numeric = [name for name in KEY_FIELDS if name != "date"]
    if table[numeric].isna().any().any():
        result.add_error("key fields contain missing values")
    if (table[numeric] < 0).any().any():
        result.add_error("key fields contain negative values")
    if not table["date"].is_monotonic_increasing:
        result.add_error("dates are not sorted in increasing order")
    for name in numeric:
        if not table[name].is_monotonic_increasing:
            result.add_warning(f"{name} is not non-decreasing")
    return result


def validate_parameters(params):
    """Check that every configuration value is numeric, finite and in range."""
    result = ValidationResult()
    for section, values in params.items():
        if not isinstance(values, dict):
            result.add_error(f"section {section} must be an object")
            continue
        for key, value in values.items():
            if isinstance(value, str):
                continue
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                result.add_error(f"{section}.{key} must be numeric")
                continue
            if not np.isfinite(value):
                result.add_error(f"{section}.{key} must be finite")
            elif key in RATE_KEYS and value < 0:
                result.add_error(f"{section}.{key} must be >= 0")
        if "N" in values and isinstance(values["N"], (int, float)) and values["N"] <= 0:
            result.add_error(f"{section}.N must be positive")
        if "dt" in values and isinstance(values["dt"], (int, float)):
            if not 0 < values["dt"] <= 1:
                result.add_error(f"{section}.dt must lie in (0, 1]")
        if "days" in values and isinstance(values["days"], (int, float)):
            if values["days"] < 1:
                result.add_error(f"{section}.days must be >= 1")
        if "perturbation_ratio" in values:
            if not 0 < values["perturbation_ratio"] < 1:
                result.add_error("SENSITIVITY.perturbation_ratio must lie in (0, 1)")
    return result


def validate_consistency(arrays, population, rel_tol=1e-6):
    """Check that compartment arrays are finite, non-negative and sum to N."""
    result = ValidationResult()
    if not arrays:
        result.add_error("no compartments supplied")
        return result
    values = [np.asarray(arrays[name], dtype=float) for name in arrays]
    lengths = {v.shape[0] for v in values}
    if len(lengths) != 1:
        result.add_error("compartment arrays have different lengths")
        return result
    stacked = np.vstack(values)
    if not np.all(np.isfinite(stacked)):
        result.add_error("compartments contain non-finite values")
        return result
    if np.any(stacked < -1e-9):
        result.add_error("compartments contain negative values")
    totals = stacked.sum(axis=0)
    deviation = float(np.max(np.abs(totals - population)))
    if deviation > rel_tol * max(population, 1.0):
        result.add_error(f"compartments deviate from N by up to {deviation:.6g}")
    return result
