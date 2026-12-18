"""Data integrity, parameter validity and result consistency checks."""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from typing import Dict, Iterable, List, Sequence

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

REQUIRED_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")


@dataclass
class ValidationResult:
    """Outcome of a single validation check."""

    check_type: str
    passed: bool
    message: str


def handle_abnormal_values(frame: pd.DataFrame, columns: Sequence[str]) -> pd.DataFrame:
    """Replace infinities, interpolate gaps, and clip negatives in numeric columns."""
    cleaned = frame.copy()
    for column in columns:
        if column not in cleaned.columns:
            continue
        series = pd.to_numeric(cleaned[column], errors="coerce")
        series = series.replace([np.inf, -np.inf], np.nan)
        missing = int(series.isna().sum())
        if missing:
            logger.warning("Column '%s': %d missing/invalid values interpolated", column, missing)
        series = series.interpolate(limit_direction="both").fillna(0.0)
        negatives = int((series < 0).sum())
        if negatives:
            logger.warning("Column '%s': %d negative values clipped to zero", column, negatives)
            series = series.clip(lower=0.0)
        cleaned[column] = series
    return cleaned


def check_input_integrity(frame: pd.DataFrame | None, expected_rows: int = 77) -> List[ValidationResult]:
    """Check the standardised input table."""
    if frame is None:
        return [ValidationResult("input_integrity", False, "no data loaded")]
    results: List[ValidationResult] = []
    missing = [name for name in REQUIRED_FIELDS if name not in frame.columns]
    results.append(ValidationResult(
        "required_columns", not missing,
        "all key fields present" if not missing else f"missing fields: {missing}"))
    rows = len(frame)
    results.append(ValidationResult(
        "row_count", rows > 0,
        f"{rows} rows loaded (PRD specification: {expected_rows} rows)"))
    if "date" in frame.columns:
        duplicates = int(frame["date"].duplicated().sum())
        results.append(ValidationResult(
            "duplicate_dates", duplicates == 0, f"{duplicates} duplicated dates"))
    if "cumulative_confirmed" in frame.columns:
        monotonic = bool(frame["cumulative_confirmed"].is_monotonic_increasing)
        results.append(ValidationResult(
            "cumulative_monotonic", monotonic,
            "cumulative confirmed cases are non-decreasing" if monotonic
            else "cumulative confirmed cases decrease at some dates"))
    present = [name for name in REQUIRED_FIELDS if name in frame.columns]
    if present:
        missing_values = int(frame[present].isna().sum().sum())
        results.append(ValidationResult(
            "missing_values", missing_values == 0, f"{missing_values} missing values"))
        negatives = int((frame[present[1:]] < 0).sum().sum()) if len(present) > 1 else 0
        results.append(ValidationResult(
            "non_negative_counts", negatives == 0, f"{negatives} negative counts"))
    return results


def check_parameter_validity(parameters: Dict[str, float]) -> List[ValidationResult]:
    """Check that every numeric parameter is finite and non-negative."""
    results = []
    for name, value in parameters.items():
        try:
            number = float(value)
        except (TypeError, ValueError):
            results.append(ValidationResult("parameter_validity", False,
                                            f"{name} is not numeric"))
            continue
        ok = math.isfinite(number) and number >= 0
        results.append(ValidationResult(
            "parameter_validity", ok,
            f"{name} = {number:g}" + ("" if ok else " is invalid")))
    return results


def check_result_consistency(result: Dict[str, np.ndarray], population: float,
                             rel_tol: float = 1e-3, name: str = "model") -> ValidationResult:
    """Check that compartments are non-negative and sum to the population."""
    keys: Iterable[str] = [k for k in ("S", "E", "I", "R", "Sq", "Eq", "H") if k in result]
    keys = list(keys)
    if not keys:
        return ValidationResult("result_consistency", False, f"{name}: no compartments")
    total = np.zeros_like(np.asarray(result[keys[0]], dtype=float))
    nonnegative = True
    for key in keys:
        values = np.asarray(result[key], dtype=float)
        total = total + values
        if np.any(values < -1e-9):
            nonnegative = False
    deviation = float(np.max(np.abs(total - population)) / population)
    passed = nonnegative and deviation <= rel_tol
    return ValidationResult(
        "result_consistency", passed,
        f"{name}: max relative deviation of total from N = {deviation:.2e}; "
        f"non-negative = {nonnegative}")
