"""File helpers, data management (CSV / JSON / text) and result consistency checks."""

import csv
import json
import logging
import os

import numpy as np

logger = logging.getLogger(__name__)


def ensure_directories(paths):
    """Create every directory in paths if it does not exist."""
    for path in paths:
        os.makedirs(path, exist_ok=True)


def _ensure_parent(path):
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)


def save_csv(path, header, rows):
    """Write rows (iterable of sequences) with a header to a CSV file."""
    _ensure_parent(path)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        writer.writerows(rows)
    return path


def _json_default(obj):
    """Convert numpy objects to native Python types for JSON serialisation."""
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, np.generic):
        return obj.item()
    return str(obj)


def save_json(path, obj):
    """Write obj as pretty-printed JSON."""
    _ensure_parent(path)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2, ensure_ascii=False, default=_json_default)
    return path


def load_json(path):
    """Read a JSON file and return the decoded object."""
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def write_lines(path, lines):
    """Write text lines to a file, one per line."""
    _ensure_parent(path)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return path


def save_series_txt(path, values, fmt="{:.0f}"):
    """Write a numeric series to a text file, one value per line."""
    return write_lines(path, [fmt.format(float(v)) for v in values])


def check_result_consistency(result, population=None, keys=("S", "E", "I", "R"), tol=1e-6):
    """Return a list of consistency issues for a simulation result.

    Checks finiteness, non-negativity and (optionally) that the compartments
    sum to the total population.
    """
    issues = []
    arrays = {k: np.asarray(result[k], dtype=float) for k in keys if k in result}
    for name, arr in arrays.items():
        if not np.all(np.isfinite(arr)):
            issues.append(f"{name} contains non-finite values")
        if np.any(arr < -tol):
            issues.append(f"{name} has negative values (min {arr.min():.4f})")
    if population is not None and arrays:
        total = np.sum(list(arrays.values()), axis=0)
        if np.max(np.abs(total - population)) > max(tol * population, 1e-3):
            issues.append(f"compartments do not sum to population {population}")
    return issues
