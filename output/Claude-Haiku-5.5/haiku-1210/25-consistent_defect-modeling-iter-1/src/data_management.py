"""File-system helpers, JSON/CSV storage, backups and result consistency checks."""

import json
import logging
import os
import shutil
from datetime import datetime

import numpy as np

from config import (BACKUP_DIR, ISOLATION_SEIR_DEFAULTS, MODEL_CONFIG_PATH,
                    SEIR_DEFAULTS, SI_DEFAULTS, SIR_DEFAULTS, SPATIAL_DEFAULTS)

logger = logging.getLogger(__name__)

COMPARTMENT_KEYS = ("S", "E", "I", "R", "Sq", "Eq", "H")


def ensure_directories(paths):
    """Create every directory in paths (no error if they already exist)."""
    for path in paths:
        os.makedirs(path, exist_ok=True)


def save_json(data, path):
    """Write a dictionary as UTF-8 JSON and return the path."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
    return path


def load_json(path):
    """Read a JSON file; returns None (and logs) if it cannot be read."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("cannot read JSON file %s: %s", path, exc)
        return None


def export_default_config(path=None):
    """Write all PRD default parameters to a JSON configuration file."""
    payload = {
        "version": "1.0",
        "SI": SI_DEFAULTS,
        "SIR": SIR_DEFAULTS,
        "SEIR": SEIR_DEFAULTS,
        "ISOLATION_SEIR": ISOLATION_SEIR_DEFAULTS,
        "SPATIAL": SPATIAL_DEFAULTS,
    }
    return save_json(payload, path or MODEL_CONFIG_PATH)


def write_text(path, text):
    """Write text (UTF-8) creating parent directories when necessary."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


def write_csv(frame, path):
    """Store a pandas DataFrame as CSV without the index."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    frame.to_csv(path, index=False, encoding="utf-8-sig")
    return path


def backup_file(path, backup_dir=BACKUP_DIR):
    """Copy a file into the backup directory with a timestamp in its name.

    Returns:
        path of the backup copy, or None if the source file does not exist.
    """
    if not os.path.isfile(path):
        return None
    os.makedirs(backup_dir, exist_ok=True)
    stem, extension = os.path.splitext(os.path.basename(path))
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    destination = os.path.join(backup_dir, f"{stem}_{stamp}{extension}")
    shutil.copy2(path, destination)
    return destination


def check_result_consistency(result, population, tolerance=1e-6):
    """Check a simulation result for finiteness, negativity and conservation.

    Returns:
        list of issue descriptions (empty when the result is consistent).
    """
    issues = []
    keys = [key for key in COMPARTMENT_KEYS if key in result]
    if not keys:
        return ["no compartment arrays found in result"]
    arrays = {key: np.asarray(result[key], dtype=float) for key in keys}
    lengths = {arr.size for arr in arrays.values()}
    if len(lengths) > 1:
        issues.append("compartment arrays have different lengths")
    scale = max(1.0, abs(float(population)))
    for key, arr in arrays.items():
        if not np.all(np.isfinite(arr)):
            issues.append(f"{key} contains non-finite values")
        if np.any(arr < -tolerance * scale):
            issues.append(f"{key} contains negative values")
    if len(lengths) == 1:
        total = sum(arrays.values())
        deviation = float(np.max(np.abs(total - population)))
        if deviation > tolerance * scale:
            issues.append(f"compartments do not sum to N (max deviation {deviation:.6g})")
    return issues
