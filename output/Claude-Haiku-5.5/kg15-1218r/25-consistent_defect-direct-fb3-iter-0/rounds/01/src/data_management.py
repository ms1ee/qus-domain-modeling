"""File input/output helpers, data integrity checks and result consistency checks."""

import datetime
import json
import logging
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


def ensure_directories(paths):
    """Create every directory in ``paths`` if it does not already exist."""
    for path in paths:
        Path(path).mkdir(parents=True, exist_ok=True)


def write_text(path, text):
    """Write a UTF-8 text file, creating parent folders as needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    logger.info("Wrote %s", path)
    return path


def save_series_txt(path, values, fmt="%.6f"):
    """Save a one-dimensional series as a plain text file (one value per line)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savetxt(path, np.asarray(values, dtype=float), fmt=fmt)
    logger.info("Wrote %s", path)
    return path


def save_csv(df, path):
    """Save a DataFrame as CSV (UTF-8 with BOM so Excel shows Chinese text)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8-sig")
    logger.info("Wrote %s", path)
    return path


def save_json(obj, path):
    """Save a JSON document with indentation."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(obj, handle, indent=2, ensure_ascii=False)
    logger.info("Wrote %s", path)
    return path


def load_json(path):
    """Load a JSON document."""
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def backup_file(path, backup_dir):
    """Copy an existing file into ``backup_dir`` with a timestamp suffix.

    Returns the backup path, or None if the source file does not exist.
    """
    path = Path(path)
    if not path.exists():
        return None
    backup_dir = Path(backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    target = backup_dir / f"{path.stem}_{stamp}{path.suffix}"
    shutil.copy2(path, target)
    logger.info("Backed up %s to %s", path, target)
    return target


def check_data_integrity(df, required_columns, numeric_columns=None):
    """Return a list of human-readable integrity problems in a data table."""
    issues = []
    if df is None:
        return ["no data table available"]
    if df.empty:
        issues.append("table is empty")
    for column in required_columns:
        if column not in df.columns:
            issues.append(f"missing required column '{column}'")
    for column in numeric_columns or []:
        if column not in df.columns:
            continue
        values = pd.to_numeric(df[column], errors="coerce")
        n_missing = int(values.isna().sum())
        if n_missing:
            issues.append(f"column '{column}' has {n_missing} missing or non-numeric values")
        n_negative = int((values < 0).sum())
        if n_negative:
            issues.append(f"column '{column}' has {n_negative} negative values")
        if values.diff().dropna().lt(0).any():
            issues.append(f"cumulative column '{column}' decreases over time")
    return issues


def check_result_consistency(result, compartments, total_population, rel_tol=1e-3):
    """Check that simulated compartments are finite, non-negative and conserve the population.

    Returns a list of problems (an empty list means the result is consistent).
    """
    issues = []
    lengths = {len(np.asarray(result[name])) for name in compartments}
    if len(lengths) > 1:
        issues.append(f"compartments have different lengths: {sorted(lengths)}")
        return issues
    arrays = np.vstack([np.asarray(result[name], dtype=float) for name in compartments])
    if not np.all(np.isfinite(arrays)):
        issues.append("result contains non-finite values")
        return issues
    minimum = float(arrays.min())
    if minimum < -1e-6 * max(1.0, total_population):
        issues.append(f"negative compartment value detected (min {minimum:.4g})")
    if total_population > 0:
        drift = float(np.max(np.abs(arrays.sum(axis=0) - total_population)) / total_population)
        if drift > rel_tol:
            issues.append(f"population not conserved (relative drift {drift:.3g})")
    return issues
