"""Data integrity, parameter validity and result consistency checks."""

from __future__ import annotations

import datetime as _dt
import math
from dataclasses import dataclass
from typing import Dict, Iterable, List, Mapping, Optional, Sequence

import numpy as np

from data_processing import KEY_COLUMNS


@dataclass
class ValidationResult:
    """Outcome of a single validation check."""

    check_name: str
    passed: bool
    message: str


class DataValidator:
    """Runs the validation checks used by the pipeline."""

    def __init__(self) -> None:
        self.validation_date = _dt.date.today()

    def validate_raw_data(self, frame) -> List[ValidationResult]:
        """Integrity checks on the loaded raw table."""
        if frame is None:
            return [ValidationResult("raw_data_loaded", False, "no raw data available")]
        results = [ValidationResult("raw_data_loaded", True, f"{len(frame)} rows loaded")]
        missing = [c for c in KEY_COLUMNS if c not in frame.columns]
        results.append(ValidationResult(
            "required_columns", not missing,
            "all key columns present" if not missing else "missing: " + ", ".join(missing)))
        if missing:
            return results
        nulls = int(frame[list(KEY_COLUMNS)].isna().sum().sum())
        results.append(ValidationResult("no_missing_values", nulls == 0,
                                        f"{nulls} missing key values"))
        duplicates = int(frame["date"].duplicated().sum())
        results.append(ValidationResult("no_duplicate_dates", duplicates == 0,
                                        f"{duplicates} duplicated dates"))
        ordered = bool(frame["date"].is_monotonic_increasing)
        results.append(ValidationResult("dates_sorted", ordered,
                                        "dates ascending" if ordered else "dates not sorted"))
        for column in KEY_COLUMNS[1:]:
            values = frame[column].to_numpy(dtype=float)
            negatives = int(np.sum(values < 0))
            results.append(ValidationResult(f"{column}_non_negative", negatives == 0,
                                            f"{negatives} negative values"))
            decreases = int(np.sum(np.diff(values) < 0))
            results.append(ValidationResult(f"{column}_non_decreasing", decreases == 0,
                                            f"{decreases} decreases"))
        return results

    def validate_parameters(self, params: Mapping[str, object],
                            non_negative: Iterable[str] = (),
                            positive: Iterable[str] = ()) -> List[ValidationResult]:
        """Check that named parameters are finite and within sign constraints."""
        results: List[ValidationResult] = []

        def _number(value) -> Optional[float]:
            if isinstance(value, bool):
                return None
            try:
                number = float(value)
            except (TypeError, ValueError):
                return None
            return number if math.isfinite(number) else None

        for key in non_negative:
            number = _number(params.get(key))
            ok = number is not None and number >= 0
            results.append(ValidationResult(f"{key}_non_negative", ok,
                                            f"{key}={params.get(key)}"))
        for key in positive:
            number = _number(params.get(key))
            ok = number is not None and number > 0
            results.append(ValidationResult(f"{key}_positive", ok,
                                            f"{key}={params.get(key)}"))
        return results

    def validate_consistency(self, compartments: Mapping[str, np.ndarray],
                             population: float) -> List[ValidationResult]:
        """Check that S+E+I+R equals N and all compartments are non-negative."""
        results: List[ValidationResult] = []
        try:
            arrays = {k: np.asarray(compartments[k], dtype=float)
                      for k in ("S", "E", "I", "R")}
        except KeyError as exc:
            return [ValidationResult("compartments_present", False, f"missing {exc}")]
        total = arrays["S"] + arrays["E"] + arrays["I"] + arrays["R"]
        deviation = float(np.max(np.abs(total - population)))
        results.append(ValidationResult(
            "population_conservation", deviation <= 1e-6 * population,
            f"max |S+E+I+R-N| = {deviation:.3e}"))
        for key, values in arrays.items():
            negatives = int(np.sum(values < 0))
            results.append(ValidationResult(f"{key}_non_negative_daily", negatives == 0,
                                            f"{negatives} negative days"))
        return results

    @staticmethod
    def all_passed(results: Sequence[ValidationResult]) -> bool:
        """True if every check passed."""
        return all(result.passed for result in results)
