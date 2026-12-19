"""Data validation: input integrity, parameter validity and result consistency."""

from __future__ import annotations

import math
from typing import Iterable, List, Mapping, Optional, Sequence

import numpy as np
import pandas as pd


class DataValidator:
    """Runs integrity, parameter and consistency checks and records messages."""

    def __init__(self) -> None:
        self.integrity_check_passed = False
        self.parameter_check_passed = False
        self.consistency_check_passed = False
        self.messages: List[str] = []

    def _fail(self, message: str) -> None:
        self.messages.append(f"ERROR: {message}")

    def _warn(self, message: str) -> None:
        self.messages.append(f"WARNING: {message}")

    def check_integrity(
        self,
        frame: Optional[pd.DataFrame],
        required_columns: Sequence[str],
        expected_rows: Optional[int] = None,
    ) -> bool:
        """Check that the input table exists, is non-empty and has the required columns."""
        passed = True
        if frame is None:
            self._fail("no input data frame supplied")
            passed = False
        elif frame.empty:
            self._fail("input data frame is empty")
            passed = False
        else:
            missing = [c for c in required_columns if c not in frame.columns]
            if missing:
                self._fail(f"missing required columns: {missing}")
                passed = False
            if expected_rows is not None and len(frame) != int(expected_rows):
                self._warn(f"expected {expected_rows} rows but found {len(frame)}")
            present = [c for c in required_columns if c in frame.columns]
            for column, count in frame[present].isna().sum().items():
                if count:
                    self._warn(f"column {column} has {int(count)} missing values (cleaned)")
        self.integrity_check_passed = passed
        return passed

    def check_parameters(
        self,
        params: Mapping[str, float],
        positive: Iterable[str] = (),
        unit_interval: Iterable[str] = (),
    ) -> bool:
        """Check that parameters are finite and inside their admissible ranges."""
        positive_set = set(positive)
        unit_set = set(unit_interval)
        passed = True
        for name, value in params.items():
            try:
                number = float(value)
            except (TypeError, ValueError):
                self._fail(f"parameter {name} is not numeric: {value!r}")
                passed = False
                continue
            if not math.isfinite(number):
                self._fail(f"parameter {name} is not finite")
                passed = False
            elif name in positive_set and number <= 0.0:
                self._fail(f"parameter {name} must be positive, got {number}")
                passed = False
            elif name in unit_set and not 0.0 <= number <= 1.0:
                self._fail(f"parameter {name} must lie in [0, 1], got {number}")
                passed = False
        self.parameter_check_passed = passed
        return passed

    def check_consistency(
        self,
        compartments: Optional[pd.DataFrame],
        population: float,
        raw: Optional[pd.DataFrame] = None,
    ) -> bool:
        """Check compartment non-negativity, population balance and cumulative monotonicity."""
        passed = True
        required = ("S", "E", "I", "R")
        if compartments is None or any(c not in compartments.columns for c in required):
            self._fail("compartment table is missing or incomplete")
            self.consistency_check_passed = False
            return False
        values = compartments[list(required)].to_numpy(dtype=float)
        if np.any(values < -1e-9):
            self._fail("negative compartment values found")
            passed = False
        if np.any(~np.isfinite(values)):
            self._fail("non-finite compartment values found")
            passed = False
        deviation = float(np.max(np.abs(values.sum(axis=1) - population)) / population)
        if deviation > 0.01:
            self._warn(f"compartments deviate from population balance by {deviation:.2%}")
        if raw is not None:
            for column in ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered"):
                if column in raw.columns and np.any(np.diff(raw[column].to_numpy(dtype=float)) < 0):
                    self._fail(f"{column} is not non-decreasing")
                    passed = False
        self.consistency_check_passed = passed
        return passed
