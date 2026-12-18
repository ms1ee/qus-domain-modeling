"""Data storage, input/consistency checks, backups and report generation."""

import datetime as _dt
import json
import os
import shutil

import numpy as np

COMPARTMENTS = ("S", "E", "I", "Sq", "Eq", "H", "R")


def _ensure_parent(path):
    """Create the parent directory of ``path`` if needed."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)


def _json_default(obj):
    """Convert numpy and date objects for JSON serialisation."""
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, (_dt.date, _dt.datetime)):
        return obj.isoformat()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def save_json(data, path):
    """Write a JSON configuration or result file. Returns the path."""
    _ensure_parent(path)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False, default=_json_default)
    return path


def load_json(path):
    """Read a JSON file and return its content."""
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def save_csv(frame, path):
    """Write a pandas DataFrame to CSV. Returns the path."""
    _ensure_parent(path)
    frame.to_csv(path, index=False)
    return path


def write_text(lines, path):
    """Write a list of lines to a UTF-8 text file. Returns the path."""
    _ensure_parent(path)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(str(line) for line in lines) + "\n")
    return path


def backup_file(path, backup_dir):
    """Copy ``path`` into ``backup_dir`` with a timestamp suffix.

    Returns the backup path, or None if the file does not exist.
    """
    if not os.path.isfile(path):
        return None
    os.makedirs(backup_dir, exist_ok=True)
    stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    target = os.path.join(backup_dir, f"{os.path.basename(path)}.{stamp}.bak")
    shutil.copy2(path, target)
    return target


def check_input_integrity(frame, required_columns):
    """Check a loaded table for missing columns, emptiness and missing values.

    Returns a list of issue messages (empty when the data are intact).
    """
    issues = []
    missing = [c for c in required_columns if c not in frame.columns]
    if missing:
        issues.append(f"missing columns: {missing}")
    if len(frame) == 0:
        issues.append("dataset is empty")
    for col in required_columns:
        if col in frame.columns:
            count = int(frame[col].isna().sum())
            if count:
                issues.append(f"column '{col}' has {count} missing values")
    return issues


def check_simulation_consistency(result, population, tolerance=1e-6):
    """Check that compartments are finite, non-negative and sum to the population.

    Returns a list of issue messages; an empty list means the result is consistent.
    """
    issues = []
    keys = [k for k in COMPARTMENTS if k in result]
    if not keys:
        return ["no compartments found in simulation result"]
    total = np.zeros(len(np.asarray(result[keys[0]])), dtype=float)
    for key in keys:
        values = np.asarray(result[key], dtype=float)
        if not np.all(np.isfinite(values)):
            issues.append(f"non-finite values in {key}")
            continue
        minimum = float(np.min(values))
        if minimum < -tolerance * max(1, population):
            issues.append(f"negative values in {key} (min={minimum:.4g})")
        total += values
    deviation = float(np.max(np.abs(total - population)))
    if deviation > max(1e-6 * population, 1e-6):
        issues.append(f"compartments do not sum to N (max deviation={deviation:.4g})")
    return issues


def write_analysis_report(path, title, sections):
    """Write the analysis summary.

    ``sections`` is a list of (heading, lines) pairs.
    """
    lines = [title, "=" * len(title),
             f"Generated: {_dt.datetime.now():%Y-%m-%d %H:%M:%S}", ""]
    for heading, body in sections:
        lines.append(heading)
        lines.append("-" * len(heading))
        lines.extend(body)
        lines.append("")
    return write_text(lines, path)
