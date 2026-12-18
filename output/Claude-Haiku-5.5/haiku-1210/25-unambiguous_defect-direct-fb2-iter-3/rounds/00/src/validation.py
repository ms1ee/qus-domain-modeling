"""Data integrity, parameter validity and result consistency checks.

These helpers are used by the data pipeline and by the main program to detect
abnormal inputs and to verify that simulation outputs remain physically
consistent (non-negative compartments, conserved total population).
"""

import logging

import numpy as np

logger = logging.getLogger(__name__)

DEFAULT_REQUIRED_COLUMNS = (
    "date",
    "cumulative_confirmed",
    "cumulative_deaths",
    "cumulative_recovered",
)


def check_dataframe_integrity(df, required_columns=DEFAULT_REQUIRED_COLUMNS):
    """Return a list of human-readable integrity issues found in a data table.

    An empty list means the table passed all checks.
    """
    issues = []
    if df is None:
        return ["no data loaded"]
    if df.empty:
        return ["data table is empty"]

    missing = [col for col in required_columns if col not in df.columns]
    if missing:
        issues.append("missing columns: " + ", ".join(missing))
        return issues

    for col in required_columns:
        if col == "date":
            continue
        n_nan = int(df[col].isna().sum())
        if n_nan:
            issues.append(f"{col}: {n_nan} missing values")
        n_neg = int((df[col] < 0).sum())
        if n_neg:
            issues.append(f"{col}: {n_neg} negative values")
        decreases = int((df[col].diff().dropna() < 0).sum())
        if decreases:
            issues.append(f"{col}: {decreases} decreases in a cumulative series")

    if df["date"].duplicated().any():
        issues.append("duplicate dates present")
    return issues


def check_result_consistency(result, keys, total=None, tol=1e-3):
    """Check a simulation result dictionary for internal consistency.

    Args:
        result: dict of numpy arrays produced by a model.
        keys: compartment keys to check (e.g. ["S", "I", "R"]).
        total: expected total population (sum of compartments), or None.
        tol: absolute tolerance for negative values and conservation.

    Returns:
        list of issue strings (empty when the result is consistent).
    """
    issues = []
    present = [k for k in keys if k in result]
    if not present:
        return ["no compartments present in result"]

    lengths = {k: len(np.atleast_1d(result[k])) for k in present}
    if len(set(lengths.values())) > 1:
        issues.append(f"inconsistent array lengths: {lengths}")

    for key in present:
        arr = np.asarray(result[key], dtype=float)
        if not np.all(np.isfinite(arr)):
            issues.append(f"{key} contains non-finite values")
        if np.any(arr < -tol):
            issues.append(f"{key} has negative values (min {arr.min():.4g})")

    if total is not None:
        stacked = sum(np.asarray(result[k], dtype=float) for k in present)
        max_dev = float(np.max(np.abs(stacked - total)))
        if max_dev > tol * max(float(total), 1.0):
            issues.append(f"population not conserved (max deviation {max_dev:.4g})")

    for issue in issues:
        logger.warning("Consistency check: %s", issue)
    return issues
