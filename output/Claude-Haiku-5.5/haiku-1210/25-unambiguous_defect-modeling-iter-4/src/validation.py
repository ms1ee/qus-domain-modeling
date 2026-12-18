"""Data integrity, parameter validity and result consistency checks."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class ValidationResult:
    """Outcome of a single validation check."""

    check_type: str
    passed: bool
    message: str


def check_dataset_integrity(df, required_columns) -> list:
    """Input data integrity checks on a standardised table."""
    results = []
    if df is None or len(df) == 0:
        results.append(ValidationResult("dataset_not_empty", False, "dataset is empty"))
        return results
    results.append(ValidationResult("dataset_not_empty", True, f"{len(df)} rows"))
    missing = [c for c in required_columns if c not in df.columns]
    results.append(ValidationResult(
        "required_columns", not missing,
        "all required columns present" if not missing else f"missing columns: {missing}"))
    if missing:
        return results
    n_na = int(df[list(required_columns)].isna().sum().sum())
    results.append(ValidationResult("missing_values", n_na == 0, f"{n_na} missing value(s)"))
    n_dup = int(df["date"].duplicated().sum())
    results.append(ValidationResult("duplicate_dates", n_dup == 0, f"{n_dup} duplicate date(s)"))
    for col in ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered"):
        series = df[col]
        n_neg = int((series < 0).sum())
        results.append(ValidationResult(f"{col}_non_negative", n_neg == 0,
                                        f"{n_neg} negative value(s)"))
        n_dec = int((series.diff() < 0).sum())
        results.append(ValidationResult(f"{col}_monotonic", n_dec == 0,
                                        f"{n_dec} decrease(s)"))
    return results


def check_parameters(params: dict, positive=(), non_negative=()) -> list:
    """Parameter validity checks: names in ``positive`` must be > 0, in ``non_negative`` >= 0."""
    results = []
    for name in positive:
        value = params.get(name)
        ok = isinstance(value, (int, float)) and np.isfinite(value) and value > 0
        results.append(ValidationResult(f"{name}_positive", bool(ok), f"{name}={value}"))
    for name in non_negative:
        value = params.get(name)
        ok = isinstance(value, (int, float)) and np.isfinite(value) and value >= 0
        results.append(ValidationResult(f"{name}_non_negative", bool(ok), f"{name}={value}"))
    return results


def check_consistency(population, susceptible, exposed, infectious, removed,
                      rel_tol: float = 1e-6) -> ValidationResult:
    """Check that S + E + I + R equals the population at every time point."""
    total = (np.asarray(susceptible, float) + np.asarray(exposed, float)
             + np.asarray(infectious, float) + np.asarray(removed, float))
    max_dev = float(np.max(np.abs(total - population))) if total.size else 0.0
    passed = max_dev <= rel_tol * float(population)
    return ValidationResult("compartment_sum_consistency", bool(passed),
                            f"max |S+E+I+R-N| = {max_dev:.6g}")


def log_results(results) -> None:
    """Log each validation result at INFO (passed) or WARNING (failed) level."""
    for res in results:
        level = logging.INFO if res.passed else logging.WARNING
        logger.log(level, "[%s] %s: %s", "PASS" if res.passed else "FAIL",
                   res.check_type, res.message)
