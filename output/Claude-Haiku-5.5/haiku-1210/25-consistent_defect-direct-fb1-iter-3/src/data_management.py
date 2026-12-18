"""Data storage, validation and result-consistency utilities."""

import json
import logging
import os
import shutil
from datetime import datetime

import numpy as np

logger = logging.getLogger("epidemic.data_management")


def ensure_directories(paths):
    """Create every directory in paths if it does not exist."""
    for path in paths:
        os.makedirs(path, exist_ok=True)


def _json_default(obj):
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    raise TypeError(f"object of type {type(obj).__name__} is not JSON serializable")


def save_json(data, path):
    """Write data as indented JSON (configuration files)."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, default=_json_default)
    return path


def load_json(path):
    """Read a JSON file; returns None if it cannot be read."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("cannot load JSON %s: %s", path, exc)
        return None


def save_csv(df, path):
    """Write a pandas DataFrame to CSV (result data)."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    df.to_csv(path, index=False)
    return path


def write_text(path, lines):
    """Write a list of lines to a UTF-8 text file."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return path


def backup_file(path):
    """Copy an existing file to a timestamped backup next to it. Returns the backup path or None."""
    if not os.path.isfile(path):
        return None
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    backup = f"{path}.{stamp}.bak"
    shutil.copy2(path, backup)
    return backup


def check_result_consistency(trajectory, population, keys, rel_tol=1e-6):
    """Check a simulated or processed trajectory for consistency.

    Verifies that the requested arrays exist with equal lengths, contain only
    finite non-negative values, and sum to the population at every time point.
    Returns a list of issue descriptions (empty if consistent).
    """
    issues = []
    missing = [k for k in keys if k not in trajectory]
    if missing:
        return [f"missing arrays: {', '.join(missing)}"]
    arrays = [np.asarray(trajectory[k], dtype=float) for k in keys]
    if len({len(a) for a in arrays}) > 1:
        return ["arrays have inconsistent lengths"]
    stacked = np.vstack(arrays)
    if not np.all(np.isfinite(stacked)):
        issues.append("non-finite values present")
    if np.any(stacked < -rel_tol * population):
        issues.append("negative compartment values present")
    deviation = float(np.max(np.abs(stacked.sum(axis=0) - population)))
    if deviation > rel_tol * population:
        issues.append(f"compartments do not sum to population (max deviation {deviation:.4g})")
    for issue in issues:
        logger.warning("consistency check: %s", issue)
    return issues
