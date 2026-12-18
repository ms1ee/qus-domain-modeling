"""Data and parameter validation utilities."""

import numpy as np

EXPECTED_ROWS = 77
EXPECTED_COLUMNS = 10


def check_raw_table(df):
    """Check the integrity of the raw table; returns a list of issue messages."""
    issues = []
    if df is None:
        issues.append("raw data table is missing")
        return issues
    if len(df) != EXPECTED_ROWS:
        issues.append(f"row count {len(df)} differs from expected {EXPECTED_ROWS}")
    if df.isnull().values.any():
        issues.append(f"{int(df.isnull().sum().sum())} missing values found (interpolated)")
    if df["date"].duplicated().any():
        issues.append("duplicated dates found")
    for column in ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered"):
        values = df[column].to_numpy(dtype=float)
        negatives = int(np.sum(values < 0))
        if negatives:
            issues.append(f"{column}: {negatives} negative values (clipped)")
        decreases = int(np.sum(np.diff(values) < 0))
        if decreases:
            issues.append(f"{column}: {decreases} decreases in a cumulative series")
    return issues


def sanitize_series(values, name="series"):
    """Replace non-finite values with 0 and clip negatives to 0.

    Returns (clean_array, number_of_fixed_values).
    """
    arr = np.asarray(values, dtype=float).copy()
    bad = ~np.isfinite(arr)
    negative = arr < 0
    fixed = int(np.sum(bad) + np.sum(negative & ~bad))
    arr[bad] = 0.0
    arr = np.clip(arr, 0.0, None)
    if fixed:
        import logging
        logging.getLogger(__name__).warning("%s: %d abnormal values fixed", name, fixed)
    return arr, fixed


def check_consistency(compartments, N):
    """Return the maximum absolute deviation of S+E+I+R from N (result consistency)."""
    total = sum(np.asarray(compartments[k], dtype=float) for k in ("S", "E", "I", "R"))
    return float(np.max(np.abs(total - N)))


def check_model_configs(params):
    """Try to instantiate every model with its configuration; return error messages."""
    from models.si_model import SIModel
    from models.sir_model import SIRModel
    from models.seir_model import SEIRModel
    from models.isolation_seir_model import IsolationSEIRModel
    from models.spatial_brownian_model import SpatialBrownianModel

    constructors = {
        "SI": SIModel,
        "SIR": SIRModel,
        "SEIR": SEIRModel,
        "ISOLATION_SEIR": IsolationSEIRModel,
        "SPATIAL": SpatialBrownianModel,
    }
    messages = []
    for section, constructor in constructors.items():
        try:
            constructor(params.get(section, {}))
        except ValueError as exc:
            messages.append(f"{section} configuration invalid: {exc}")
    return messages
