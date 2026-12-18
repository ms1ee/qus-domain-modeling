"""Data validation: input integrity, parameter validity, result consistency."""

import math
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

EXPECTED_SOURCE_COLUMNS = 10
COMPARTMENT_KEYS = ("S", "E", "I", "R", "Sq", "Eq", "H")
NON_POSITIVE_KEYS = ("days", "dt", "N", "grid_size", "num_individuals", "population")


class DataValidator:
    """Result of one validation check (domain model: DataValidator)."""

    def __init__(self, check_type: str):
        self.check_type = check_type
        self.passed = True
        self._errors: List[str] = []

    @property
    def error_message(self) -> str:
        """All failure messages joined into one string."""
        return "; ".join(self._errors)

    def check(self, condition: bool, message: str) -> bool:
        """Record a failure message when the condition is False."""
        if not condition:
            self.passed = False
            self._errors.append(message)
        return bool(condition)


def validate_dataset(frame, source_shape: Optional[Tuple[int, int]]) -> DataValidator:
    """Integrity checks on the standardised epidemic table."""
    validator = DataValidator("dataset_integrity")
    validator.check(frame is not None and not frame.empty, "dataset is empty")
    if source_shape is not None:
        validator.check(source_shape[1] == EXPECTED_SOURCE_COLUMNS,
                        f"expected {EXPECTED_SOURCE_COLUMNS} source columns, "
                        f"found {source_shape[1]}")
    if frame is None or frame.empty:
        return validator
    validator.check(int(frame["date"].isna().sum()) == 0, "missing dates remain")
    for column in ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered"):
        values = frame[column].to_numpy(dtype=float)
        validator.check(bool(np.all(np.isfinite(values))), f"{column} has non-finite values")
        validator.check(bool(np.all(values >= 0)), f"{column} has negative values")
        validator.check(bool(np.all(np.diff(values) >= 0)),
                        f"{column} is not non-decreasing")
    validator.check(bool(frame["date"].is_monotonic_increasing), "dates are not sorted")
    return validator


def validate_parameters(parameters: Mapping) -> List[DataValidator]:
    """Parameter validity checks for every configuration section."""
    validator = DataValidator("parameter_validity")
    for section, values in parameters.items():
        if not isinstance(values, Mapping):
            continue
        for key, value in values.items():
            if value is None or isinstance(value, (bool, str)):
                continue
            if not isinstance(value, (int, float)):
                continue
            if not math.isfinite(float(value)):
                validator.check(False, f"{section}.{key} is not finite")
                continue
            validator.check(float(value) >= 0, f"{section}.{key} is negative")
            if key in NON_POSITIVE_KEYS:
                validator.check(float(value) > 0, f"{section}.{key} must be positive")
    return [validator]


def validate_compartments(compartments: Mapping[str, Sequence[float]],
                          population: float) -> DataValidator:
    """Consistency of the processed S, E, I, R series with the population."""
    validator = DataValidator("compartment_consistency")
    arrays = [np.asarray(v, dtype=float) for v in compartments.values()]
    if not arrays:
        validator.check(False, "no compartments supplied")
        return validator
    total = np.sum(arrays, axis=0)
    validator.check(all(bool(np.all(np.isfinite(a))) for a in arrays),
                    "compartments contain non-finite values")
    validator.check(all(bool(np.all(a >= -1e-9)) for a in arrays),
                    "compartments contain negative values")
    tolerance = 1e-6 * float(population)
    validator.check(bool(np.max(np.abs(total - population)) <= tolerance),
                    "compartments do not sum to the population")
    return validator


def validate_result_consistency(result: Mapping, expected_total: float) -> DataValidator:
    """Check that the compartment arrays of a simulation conserve the total."""
    validator = DataValidator("result_consistency")
    arrays = [np.asarray(result[k], dtype=float) for k in COMPARTMENT_KEYS if k in result]
    if not arrays:
        validator.check(False, "result contains no compartment arrays")
        return validator
    total = np.sum(arrays, axis=0)
    validator.check(all(bool(np.all(np.isfinite(a))) for a in arrays),
                    "result contains non-finite values")
    validator.check(bool(np.max(np.abs(total - expected_total))
                         <= 1e-4 * float(expected_total)),
                    "compartments are not conserved")
    return validator


def validate_all(checks: Sequence[DataValidator]) -> Dict[str, bool]:
    """Map each check type to its pass/fail status."""
    return {check.check_type: check.passed for check in checks}
