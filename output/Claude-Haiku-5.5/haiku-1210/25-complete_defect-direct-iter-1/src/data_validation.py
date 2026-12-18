"""Data validation: input integrity, parameter validity and result consistency."""

import logging

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

STANDARD_COLUMNS = ("date", "cumulative_confirmed", "cumulative_deaths",
                    "cumulative_recovered")
EXPECTED_ROWS = 77


def validate_population(population):
    """Raise ValueError unless population is a positive finite number."""
    if isinstance(population, bool) or not isinstance(population, (int, float, np.number)):
        raise ValueError(f"population must be numeric, got {population!r}")
    if not np.isfinite(population) or population <= 0:
        raise ValueError(f"population must be positive, got {population!r}")
    return float(population)


def clean_raw_frame(frame):
    """Clean a standardised raw DataFrame.

    Steps (abnormal data handling):
        * rows with unparsable dates are dropped
        * non-numeric / missing counts are interpolated (then zero-filled)
        * negative counts are clipped to zero
        * duplicate dates are removed and rows sorted by date
        * cumulative series are forced to be non-decreasing

    Returns (cleaned DataFrame, list of issue messages).
    """
    issues = []
    out = frame.copy()

    out["date"] = pd.to_datetime(out["date"], errors="coerce")
    bad_dates = int(out["date"].isna().sum())
    if bad_dates:
        issues.append(f"{bad_dates} rows with invalid dates were dropped")
        out = out.dropna(subset=["date"])

    for col in STANDARD_COLUMNS[1:]:
        out[col] = pd.to_numeric(out[col], errors="coerce")
        missing = int(out[col].isna().sum())
        if missing:
            issues.append(f"{col}: {missing} missing values were interpolated")
        out[col] = out[col].interpolate(limit_direction="both").fillna(0.0)
        if (out[col] < 0).any():
            issues.append(f"{col}: negative values were clipped to zero")
            out[col] = out[col].clip(lower=0.0)

    out = out.sort_values("date").drop_duplicates("date").reset_index(drop=True)
    if len(out) != EXPECTED_ROWS:
        issues.append(f"expected {EXPECTED_ROWS} daily rows, found {len(out)}")

    for col in STANDARD_COLUMNS[1:]:
        values = out[col].to_numpy(dtype=float)
        if np.any(np.diff(values) < 0):
            issues.append(f"{col}: cumulative series was not monotone and was corrected")
            out[col] = np.maximum.accumulate(values)
    return out, issues


def check_compartments(compartments, population):
    """Check result consistency of S, E, I, R.

    Verifies that the four compartments sum to the population, are finite
    and are non-negative. Returns a list of issue messages (empty if OK).
    """
    issues = []
    total = sum(np.asarray(compartments[k], dtype=float) for k in ("S", "E", "I", "R"))
    if not np.allclose(total, population, rtol=1e-9, atol=1e-3):
        issues.append("S+E+I+R does not equal the population at every day")
    for key, values in compartments.items():
        arr = np.asarray(values, dtype=float)
        if not np.all(np.isfinite(arr)):
            issues.append(f"{key} contains non-finite values")
        if np.any(arr < -1e-9):
            issues.append(f"{key} contains negative values")
    for msg in issues:
        logger.warning("consistency check: %s", msg)
    return issues


def check_series_length(observed, predicted, label):
    """Raise ValueError when an observed and a predicted series differ in length."""
    if len(observed) != len(predicted):
        raise ValueError(f"{label}: observed length {len(observed)} != "
                         f"predicted length {len(predicted)}")
