"""Data and parameter validation utilities."""

import math
from dataclasses import dataclass

import numpy as np

from data_processing import CUMULATIVE_FIELDS, KEY_FIELDS, NUMERIC_FIELDS

# name: (minimum value, strictly greater than minimum?)
PARAMETER_RULES = {
    "N": (1, False),
    "beta": (0.0, False),
    "sigma": (0.0, False),
    "gamma": (0.0, True),
    "r": (0.0, False),
    "q": (0.0, False),
    "deltaI": (0.0, False),
    "gammaI": (0.0, False),
    "lambda_val": (0.0, False),
    "deltaH": (0.0, False),
    "alpha": (0.0, False),
    "sigma_rate": (0.0, False),
    "v1": (0.0, False),
    "v2": (0.0, False),
    "isolation_duration": (0.0, False),
    "transmission_distance": (0.0, True),
    "dt": (0.0, True),
    "days": (1, False),
}


@dataclass
class ValidationResult:
    """Outcome of a single validation check."""

    check_name: str
    passed: bool
    message: str


class DataValidator:
    """Performs input integrity, parameter validity and result consistency checks."""

    def __init__(self, check_type="data"):
        self.check_type = check_type

    def check_raw_integrity(self, table):
        """Integrity checks on the cleaned raw table."""
        if table is None:
            return [ValidationResult("raw_table_loaded", False, "no raw table available")]
        results = []
        columns_ok = set(KEY_FIELDS).issubset(table.columns)
        results.append(ValidationResult("required_columns", columns_ok,
                                        "all key fields present" if columns_ok else "missing key fields"))
        results.append(ValidationResult("non_empty", len(table) > 0, f"{len(table)} rows"))
        if "date" in table.columns:
            no_missing = bool(table["date"].notna().all())
            results.append(ValidationResult("no_missing_dates", no_missing,
                                            "no missing dates" if no_missing else "missing dates present"))
        if columns_ok:
            monotone = all(bool(np.all(np.diff(table[f].to_numpy(dtype=float)) >= 0))
                           for f in CUMULATIVE_FIELDS)
            results.append(ValidationResult("cumulative_monotone", monotone,
                                            "cumulative counts are non-decreasing" if monotone
                                            else "cumulative counts decrease somewhere"))
            non_negative = bool(np.all(table[list(NUMERIC_FIELDS)].to_numpy(dtype=float) >= 0))
            results.append(ValidationResult("non_negative", non_negative,
                                            "all counts non-negative" if non_negative
                                            else "negative counts present"))
        return results

    def check_parameters(self, params):
        """Check numeric parameters against PARAMETER_RULES. Returns a list of results."""
        results = []
        for name, value in params.items():
            if name not in PARAMETER_RULES or value is None:
                continue
            minimum, strict = PARAMETER_RULES[name]
            try:
                number = float(value)
            except (TypeError, ValueError):
                results.append(ValidationResult(f"param_{name}", False, f"{name} is not numeric"))
                continue
            finite = math.isfinite(number)
            ok = finite and (number > minimum if strict else number >= minimum)
            message = f"{name}={number}" + ("" if ok else f" violates bound (min {'>' if strict else '>='} {minimum})")
            results.append(ValidationResult(f"param_{name}", ok, message))
        return results

    def check_series(self, series, population_n, tolerance=1e-3):
        """Consistency checks: finite, non-negative, and S+E+I+R close to N."""
        results = []
        arrays = {k: np.asarray(v, dtype=float) for k, v in series.items()}
        finite = all(bool(np.all(np.isfinite(a))) for a in arrays.values())
        results.append(ValidationResult("series_finite", finite,
                                        "all values finite" if finite else "non-finite values found"))
        non_negative = all(bool(np.all(a >= -1e-9)) for a in arrays.values())
        results.append(ValidationResult("series_non_negative", non_negative,
                                        "all values non-negative" if non_negative else "negative values found"))
        if {"S", "E", "I", "R"}.issubset(arrays):
            total = arrays["S"] + arrays["E"] + arrays["I"] + arrays["R"]
            deviation = float(np.max(np.abs(total - population_n))) / float(population_n)
            ok = deviation <= tolerance
            results.append(ValidationResult("compartment_sum", ok,
                                            f"max relative deviation of S+E+I+R from N: {deviation:.2e}"))
        return results

    @staticmethod
    def summarize(results):
        """Return a human-readable multi-line summary of validation results."""
        lines = []
        for item in results:
            status = "PASS" if item.passed else "FAIL"
            lines.append(f"[{status}] {item.check_name}: {item.message}")
        return lines

    @staticmethod
    def all_passed(results):
        return all(item.passed for item in results)
