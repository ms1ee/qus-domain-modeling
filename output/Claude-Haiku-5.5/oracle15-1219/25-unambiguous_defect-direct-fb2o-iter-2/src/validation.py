"""Input validation, parameter checks and result consistency checks."""

import logging
import math

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


def require_finite(name, value):
    """Return ``value`` as float after checking that it is a finite number."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number, got {value!r}")
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def require_positive(name, value):
    """Return ``value`` as float, requiring it to be strictly positive."""
    number = require_finite(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {number}")
    return number


def require_non_negative(name, value):
    """Return ``value`` as float, requiring it to be >= 0."""
    number = require_finite(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {number}")
    return number


def require_days(days):
    """Return the number of simulated days as a positive int."""
    number = require_finite("days", days)
    if number < 1 or number != int(number):
        raise ValueError(f"days must be a positive integer, got {days}")
    return int(number)


def require_time_step(dt):
    """Return the time step (in days), which must lie in (0, 1]."""
    number = require_finite("dt", dt)
    if not 0.0 < number <= 1.0:
        raise ValueError(f"dt must lie in (0, 1] days, got {dt}")
    return number


def check_population_sum(total, compartments, rel_tol=1e-6):
    """Verify that the compartment initial values add up to the population."""
    total = float(total)
    compartment_sum = sum(float(v) for v in compartments.values())
    if abs(compartment_sum - total) > rel_tol * max(total, 1.0):
        raise ValueError(
            f"initial compartments {compartments} sum to {compartment_sum}, "
            f"expected N={total}"
        )
    return True


def check_result_arrays(result, compartments, total, rel_tol=1e-3):
    """Check simulation output for NaN/inf, negative values and conservation.

    Returns a list of issue descriptions (empty when the result is consistent).
    """
    issues = []
    for key in compartments:
        if key not in result:
            issues.append(f"missing array '{key}'")
            continue
        arr = np.asarray(result[key], dtype=float)
        if not np.all(np.isfinite(arr)):
            issues.append(f"'{key}' contains non-finite values")
        if np.any(arr < -1e-6 * max(total, 1.0)):
            issues.append(f"'{key}' has negative values")
    if all(k in result for k in compartments) and total:
        stacked = sum(np.asarray(result[k], dtype=float) for k in compartments)
        if np.max(np.abs(stacked - total)) > rel_tol * total:
            issues.append("compartment totals are not conserved")
    for issue in issues:
        logger.warning("Consistency check: %s", issue)
    return issues


def check_raw_dataframe(df, required=("date", "cumulative_confirmed")):
    """Integrity checks on the standardised raw epidemic table.

    Returns a list of issue descriptions; problems are logged, not raised.
    """
    issues = []
    if df is None or df.empty:
        issues.append("table is empty")
        for issue in issues:
            logger.warning("Data check: %s", issue)
        return issues

    for col in required:
        if col not in df.columns:
            issues.append(f"missing required field '{col}'")

    if "date" in df.columns:
        dates = pd.to_datetime(df["date"], errors="coerce")
        n_bad = int(dates.isna().sum())
        if n_bad:
            issues.append(f"{n_bad} rows have unparseable dates")
        n_dup = int(dates.dropna().duplicated().sum())
        if n_dup:
            issues.append(f"{n_dup} duplicated dates")

    for col in ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered"):
        if col not in df.columns:
            continue
        values = pd.to_numeric(df[col], errors="coerce")
        n_missing = int(values.isna().sum())
        if n_missing:
            issues.append(f"'{col}' has {n_missing} missing or non-numeric values")
        valid = values.dropna()
        if (valid < 0).any():
            issues.append(f"'{col}' has negative values")
        if (valid.diff().dropna() < 0).any():
            issues.append(f"'{col}' is not monotone non-decreasing")

    for issue in issues:
        logger.warning("Data check: %s", issue)
    return issues
