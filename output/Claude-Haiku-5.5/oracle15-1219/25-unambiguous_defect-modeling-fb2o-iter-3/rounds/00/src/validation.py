"""Input integrity, parameter validity and result consistency checks."""
from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

import numpy as np
import pandas as pd

# Compartment names that can appear in simulation results.
COMPARTMENTS = ("S", "E", "I", "Sq", "Eq", "H", "R")


@dataclass
class ValidationResult:
    """Outcome of a single validation check."""

    check_type: str
    passed: bool
    message: str


def check_column_count(count: int, expected: int) -> ValidationResult:
    """Check the number of columns in the raw input table."""
    ok = count == expected
    return ValidationResult("column_count", ok,
                            f"{count} columns found, expected {expected}")


def check_data_integrity(frame, expected_rows=None,
                         required_fields: Iterable[str] = ()) -> list[ValidationResult]:
    """Check row count, presence of required fields and value quality."""
    if frame is None:
        return [ValidationResult("data_integrity", False, "no data loaded")]
    results = []
    if expected_rows is not None:
        results.append(ValidationResult(
            "row_count", len(frame) == expected_rows,
            f"{len(frame)} rows found, expected {expected_rows}"))
    missing = [f for f in required_fields if f not in frame.columns]
    results.append(ValidationResult(
        "required_fields", not missing,
        "all required fields present" if not missing
        else f"missing fields: {', '.join(missing)}"))
    for column in frame.columns:
        if column == "date":
            continue
        values = pd.to_numeric(frame[column], errors="coerce")
        n_missing = int(values.isna().sum())
        n_negative = int((values < 0).sum())
        results.append(ValidationResult(
            "field_values", n_missing == 0 and n_negative == 0,
            f"{column}: {n_missing} missing or non-numeric, {n_negative} negative"))
    return results


def check_parameters(params: Mapping, positive: Iterable[str] = (),
                     non_negative: Iterable[str] = (),
                     upper_bounds: Mapping | None = None) -> list[ValidationResult]:
    """Check numeric parameters for finiteness, sign and upper bounds."""
    positive = set(positive)
    non_negative = set(non_negative)
    upper_bounds = dict(upper_bounds or {})
    results = []
    for name, value in params.items():
        try:
            number = float(value)
        except (TypeError, ValueError):
            results.append(ValidationResult("parameter_validity", False,
                                            f"{name} is not numeric"))
            continue
        ok = math.isfinite(number)
        if name in positive:
            ok = ok and number > 0
        if name in non_negative:
            ok = ok and number >= 0
        if name in upper_bounds:
            ok = ok and number <= upper_bounds[name]
        results.append(ValidationResult("parameter_validity", ok, f"{name}={number}"))
    return results


def check_result_consistency(result: Mapping, population: float, label: str,
                             tolerance: float = 1e-6) -> list[ValidationResult]:
    """Check finiteness, non-negativity and population conservation of a result."""
    present = [key for key in COMPARTMENTS if key in result]
    if not present:
        return [ValidationResult("result_consistency", False,
                                 f"{label}: no compartments in result")]
    arrays = {key: np.asarray(result[key], dtype=float) for key in present}
    results = []
    finite = all(bool(np.all(np.isfinite(a))) for a in arrays.values())
    results.append(ValidationResult("finite_values", finite,
                                    f"{label}: all compartment values finite"))
    min_value = min(float(a.min()) for a in arrays.values())
    results.append(ValidationResult(
        "non_negativity", min_value >= -tolerance * population,
        f"{label}: minimum compartment value {min_value:.6g}"))
    total = sum(arrays.values())
    max_dev = float(np.max(np.abs(total - population)))
    results.append(ValidationResult(
        "population_conservation", max_dev <= tolerance * population,
        f"{label}: maximum deviation of total from N is {max_dev:.3g}"))
    return results
