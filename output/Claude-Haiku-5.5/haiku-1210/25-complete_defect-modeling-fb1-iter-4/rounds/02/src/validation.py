"""Data validation: input integrity, parameter validity and result consistency."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from data_processing import KEY_FIELDS


@dataclass
class ValidationResult:
    """Outcome of a single validation rule."""

    rule_name: str
    passed: bool
    message: str


def check_dataset_integrity(
    raw_frame: Optional[pd.DataFrame],
    column_mapping: Mapping[str, str],
    expected_rows: int = 77,
    expected_columns: int = 10,
) -> List[ValidationResult]:
    """Check the raw epidemic table for completeness and plausibility.

    Failed rules are reported, not raised, so that the pipeline can continue
    with the abnormal-data handling implemented in DataProcessor.
    """
    results: List[ValidationResult] = []
    if raw_frame is None or raw_frame.empty:
        results.append(ValidationResult("dataset_loaded", False, "no data loaded"))
        return results
    results.append(ValidationResult("dataset_loaded", True, "data loaded"))

    rows, cols = raw_frame.shape
    results.append(
        ValidationResult("row_count", rows == expected_rows,
                         f"{rows} rows (expected {expected_rows})")
    )
    results.append(
        ValidationResult("column_count", cols == expected_columns,
                         f"{cols} columns (expected {expected_columns})")
    )

    missing_fields = [field for field in KEY_FIELDS if field not in column_mapping]
    results.append(
        ValidationResult("required_fields", not missing_fields,
                         "all key fields present" if not missing_fields
                         else f"missing key fields: {missing_fields}")
    )
    if missing_fields:
        return results

    for field in KEY_FIELDS:
        column = column_mapping[field]
        if field == "date":
            values = pd.to_datetime(raw_frame[column], errors="coerce")
            n_bad = int(values.isna().sum())
            results.append(
                ValidationResult(f"missing_values[{field}]", n_bad == 0,
                                 f"{n_bad} unparseable dates")
            )
            continue
        values = pd.to_numeric(raw_frame[column], errors="coerce")
        n_bad = int(values.isna().sum())
        results.append(
            ValidationResult(f"missing_values[{field}]", n_bad == 0,
                             f"{n_bad} missing or non-numeric values")
        )
        n_negative = int((values < 0).sum())
        results.append(
            ValidationResult(f"non_negative[{field}]", n_negative == 0,
                             f"{n_negative} negative values")
        )
        if field.startswith("cumulative"):
            n_decrease = int((values.diff() < 0).sum())
            results.append(
                ValidationResult(f"monotonic[{field}]", n_decrease == 0,
                                 f"{n_decrease} decreases in a cumulative series")
            )
    return results


def check_parameter_validity(
    params: Mapping[str, float], bounds: Mapping[str, Tuple[float, float]]
) -> List[ValidationResult]:
    """Check that every parameter is finite and inside its allowed interval."""
    results: List[ValidationResult] = []
    for name, (low, high) in bounds.items():
        if name not in params:
            results.append(ValidationResult(f"parameter[{name}]", False, "missing"))
            continue
        value = params[name]
        ok = value is not None and np.isfinite(value) and low <= value <= high
        results.append(
            ValidationResult(f"parameter[{name}]", bool(ok),
                             f"value {value} within [{low}, {high}]")
        )
    return results


def assert_parameters_valid(
    params: Mapping[str, float], bounds: Mapping[str, Tuple[float, float]]
) -> None:
    """Raise ValueError listing every parameter that fails its check."""
    failures = [r for r in check_parameter_validity(params, bounds) if not r.passed]
    if failures:
        details = "; ".join(f"{r.rule_name}: {r.message}" for r in failures)
        raise ValueError(f"invalid parameters: {details}")


def check_result_consistency(
    result: Mapping[str, np.ndarray], population: int, tolerance: float = 1e-6
) -> List[ValidationResult]:
    """Check a simulation result for finiteness, non-negativity and mass balance."""
    results: List[ValidationResult] = []
    compartments = [key for key in ("S", "E", "I", "R", "Sq", "Eq", "H") if key in result]
    if not compartments:
        return [ValidationResult("compartments_present", False, "no compartments in result")]
    arrays = {key: np.asarray(result[key], dtype=float) for key in compartments}
    finite = all(np.all(np.isfinite(arr)) for arr in arrays.values())
    results.append(ValidationResult("finite_values", bool(finite), "all values finite"))
    minimum = min(float(np.min(arr)) for arr in arrays.values())
    results.append(
        ValidationResult("non_negative", minimum >= -tolerance,
                         f"minimum value {minimum:.3g}")
    )
    total = np.sum(list(arrays.values()), axis=0)
    deviation = float(np.max(np.abs(total - population))) / max(population, 1)
    results.append(
        ValidationResult("mass_balance", deviation <= 1e-4,
                         f"relative deviation from N: {deviation:.3g}")
    )
    return results


def all_passed(results: Sequence[ValidationResult]) -> bool:
    """Return True when every validation result passed."""
    return all(result.passed for result in results)


def format_validation_results(results: Sequence[ValidationResult]) -> List[str]:
    """Render validation results as human-readable lines."""
    return [
        f"[{'PASS' if r.passed else 'FAIL'}] {r.rule_name}: {r.message}" for r in results
    ]
