"""Data validation: input integrity, parameter validity and result consistency."""

import logging
import math
from dataclasses import dataclass

import numpy as np

from data_processing import KEY_FIELDS, NUMERIC_FIELDS

LOGGER = logging.getLogger("epidemic_project.validation")


@dataclass
class ValidationResult:
    """Outcome of one validation check."""

    checkType: str
    passed: bool
    message: str


class DataValidator:
    """Collects validation results for the whole run."""

    def __init__(self):
        self.results = []

    def _add(self, check_type, passed, message):
        result = ValidationResult(check_type, bool(passed), message)
        self.results.append(result)
        level = logging.INFO if result.passed else logging.WARNING
        LOGGER.log(level, "[%s] %s: %s", check_type, "PASS" if passed else "FAIL", message)
        return result

    def check_raw_data(self, frame):
        """Input integrity: required columns, row count, missing values, monotone totals."""
        if frame is None:
            return self._add("raw_data", False, "no raw data available")
        missing = [field for field in KEY_FIELDS if field not in frame.columns]
        self._add("raw_columns", not missing,
                  "all key fields present" if not missing else f"missing fields: {missing}")
        self._add("raw_rows", len(frame) >= 2, f"{len(frame)} rows loaded")
        self._add("duplicate_dates", not frame["date"].duplicated().any(),
                  "no duplicated dates")
        dates = frame["date"]
        self._add("date_order", bool(dates.is_monotonic_increasing),
                  "dates are in ascending order")
        for field in NUMERIC_FIELDS:
            if field not in frame.columns:
                continue
            values = frame[field]
            nan_count = int(values.isna().sum())
            self._add(f"missing_{field}", nan_count == 0,
                      f"{nan_count} missing values in {field} (imputed during preprocessing)")
            negatives = int((values < 0).sum())
            self._add(f"negative_{field}", negatives == 0,
                      f"{negatives} negative values in {field}")
            decreases = int((values.diff() < 0).sum())
            self._add(f"monotone_{field}", decreases == 0,
                      f"{decreases} decreasing steps in cumulative {field}")

    def check_parameters(self, model_name, params):
        """Parameter validity: finite values, non-negative rates, positive scales."""
        for name, value in params.items():
            ok = isinstance(value, (int, float, np.floating)) and math.isfinite(float(value))
            self._add(f"parameter_{model_name}_{name}", ok and float(value) >= 0,
                      f"{name} = {value}" + ("" if ok and float(value) >= 0
                                             else " is invalid (not finite or negative)"))

    def check_conservation(self, model_name, result, keys, total, tol=1e-6):
        """Result consistency: the compartments must sum to the total population."""
        arrays = [np.asarray(result[key], dtype=float) for key in keys]
        summed = np.sum(arrays, axis=0)
        deviation = float(np.max(np.abs(summed - total))) / max(float(total), 1.0)
        return self._add(f"conservation_{model_name}", deviation <= tol,
                         f"max relative deviation of sum({', '.join(keys)}) from {total}: "
                         f"{deviation:.3e}")

    def check_nonnegative(self, model_name, result, keys):
        """Result consistency: all compartments must be non-negative and finite."""
        ok = True
        for key in keys:
            values = np.asarray(result[key], dtype=float)
            ok = ok and bool(np.all(np.isfinite(values))) and bool(np.all(values >= -1e-9))
        return self._add(f"nonnegative_{model_name}", ok,
                         f"compartments {', '.join(keys)} are finite and non-negative")

    @property
    def all_passed(self):
        """True when every recorded check passed."""
        return all(result.passed for result in self.results)

    def summary_lines(self):
        """Human-readable list of all check outcomes."""
        lines = [f"[{'PASS' if r.passed else 'FAIL'}] {r.checkType}: {r.message}"
                 for r in self.results]
        lines.append(f"Overall: {'all checks passed' if self.all_passed else 'some checks failed'}")
        return lines
