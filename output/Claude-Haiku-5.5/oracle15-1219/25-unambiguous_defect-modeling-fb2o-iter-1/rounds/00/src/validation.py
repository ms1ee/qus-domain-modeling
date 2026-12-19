"""Input integrity, parameter validity, result consistency and anomaly checks."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Iterable, List, Mapping, Optional, Sequence

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class ValidationResult:
    """Outcome of one validation check."""

    check_type: str
    passed: bool
    message: str


def _result(check: str, passed: bool, message: str) -> ValidationResult:
    """Create a result and log it at INFO (pass) or WARNING (fail) level."""
    logger.log(logging.INFO if passed else logging.WARNING, "[%s] %s", check, message)
    return ValidationResult(check, bool(passed), message)


def check_raw_table(table, expected_rows: Optional[int], columns: Sequence[str]) -> List[ValidationResult]:
    """Input integrity checks for the loaded epidemic table."""
    if table is None:
        return [_result("input_integrity", False, "no data table loaded")]
    results = []
    n_rows = len(table)
    if expected_rows is not None:
        results.append(_result("input_integrity", n_rows == expected_rows,
                               f"row count {n_rows} (expected {expected_rows})"))
    missing = [c for c in columns if c not in table.columns]
    results.append(_result("input_integrity", not missing,
                           "all required columns present" if not missing
                           else f"missing columns: {missing}"))
    if missing:
        return results
    values = table[list(columns)]
    n_missing = int(values.isna().sum().sum())
    results.append(_result("input_integrity", n_missing == 0,
                           f"{n_missing} missing values in required columns"))
    for column in columns[1:]:
        series = table[column].to_numpy(dtype=float)
        decreases = int(np.sum(np.diff(series) < 0))
        results.append(_result("anomaly_check", decreases == 0,
                               f"'{column}' has {decreases} decreases (cumulative series)"))
        negatives = int(np.sum(series < 0))
        results.append(_result("anomaly_check", negatives == 0,
                               f"'{column}' has {negatives} negative values"))
    return results


def check_parameters(params: Mapping[str, float], non_negative: Iterable[str] = (),
                     positive: Iterable[str] = ()) -> List[ValidationResult]:
    """Parameter validity checks: finiteness and sign constraints."""
    non_negative = set(non_negative)
    positive = set(positive)
    results = []
    for name, value in params.items():
        try:
            number = float(value)
        except (TypeError, ValueError):
            results.append(_result("parameter_validity", False, f"{name} is not numeric"))
            continue
        if not np.isfinite(number):
            results.append(_result("parameter_validity", False, f"{name} is not finite"))
        elif name in positive and number <= 0:
            results.append(_result("parameter_validity", False, f"{name}={number} must be > 0"))
        elif name in non_negative and number < 0:
            results.append(_result("parameter_validity", False, f"{name}={number} must be >= 0"))
        else:
            results.append(_result("parameter_validity", True, f"{name}={number} is valid"))
    return results


def check_population_balance(arrays: Mapping[str, np.ndarray], population: float,
                             tolerance: float = 1e-6,
                             label: str = "simulation") -> List[ValidationResult]:
    """Result consistency: compartments must sum to the population and stay non-negative."""
    if population <= 0:
        return [_result("result_consistency", False, "population must be positive")]
    stacked = np.vstack([np.asarray(a, dtype=float) for a in arrays.values()])
    total = stacked.sum(axis=0)
    rel_dev = float(np.max(np.abs(total - population))) / population
    results = [_result("result_consistency", rel_dev <= tolerance,
                       f"{label}: max relative deviation of total population {rel_dev:.3e}")]
    min_value = float(stacked.min())
    results.append(_result("result_consistency", min_value >= -1e-9,
                           f"{label}: minimum compartment value {min_value:.4g}"))
    return results


def summarize_results(results: Sequence[ValidationResult]) -> str:
    """One-line summary of a list of validation results."""
    passed = sum(1 for r in results if r.passed)
    return f"{passed}/{len(results)} validation checks passed"
