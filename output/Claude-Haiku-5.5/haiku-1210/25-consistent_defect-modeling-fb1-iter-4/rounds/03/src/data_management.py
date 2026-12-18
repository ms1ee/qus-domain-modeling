"""Data storage, backup, configuration I/O and result consistency checks."""

import json
import logging
import os
import shutil
from datetime import datetime

import numpy as np

import config

logger = logging.getLogger(__name__)


def save_json(obj, path):
    """Write an object to a JSON file (UTF-8, indented)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(obj, handle, indent=2, ensure_ascii=False, default=float)
    return path


def load_json(path):
    """Read a JSON file; returns None (and logs) if it cannot be read."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Cannot read JSON file %s: %s", path, exc)
        return None


def write_text(path, text):
    """Write text to a file, creating parent directories as needed."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


def save_dataframe_csv(frame, path):
    """Write a pandas DataFrame to CSV."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    frame.to_csv(path, index=False)
    return path


def backup_file(path, backup_dir=config.BACKUP_DIR):
    """Copy a file into the backup directory with a timestamp suffix.

    Returns the backup path, or None if the source file does not exist.
    """
    if not os.path.isfile(path):
        logger.warning("Nothing to back up at %s", path)
        return None
    os.makedirs(backup_dir, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base, ext = os.path.splitext(os.path.basename(path))
    target = os.path.join(backup_dir, f"{base}_{stamp}{ext}")
    shutil.copy2(path, target)
    logger.info("Backup created: %s", target)
    return target


def write_model_config(path=config.MODEL_CONFIG_PATH):
    """Store the default model parameter sets as a JSON configuration file."""
    payload = {
        "SI": config.SI_PARAMS,
        "SIR": config.SIR_PARAMS,
        "SEIR": config.SEIR_PARAMS,
        "ISOLATION_SEIR": config.ISOLATION_SEIR_PARAMS,
        "SPATIAL": config.SPATIAL_PARAMS,
        "ISOLATION_STRATEGIES": {
            name: list(values) for name, values in config.ISOLATION_STRATEGIES.items()
        },
        "HUBEI_POPULATION": config.HUBEI_POPULATION,
        "LATENT_PERIOD_DAYS": config.LATENT_PERIOD_DAYS,
    }
    return save_json(payload, path)


def check_result_consistency(result, population, tolerance=1e-6, label="model"):
    """Check that compartments are non-negative and sum to the population.

    Only keys S, E, I, R, Sq, Eq, H present in ``result`` are considered.
    Returns a list of issue strings (empty if consistent).
    """
    issues = []
    keys = [key for key in ("S", "E", "I", "R", "Sq", "Eq", "H") if key in result]
    if not keys:
        return [f"{label}: no compartments present"]

    for key in keys:
        values = np.asarray(result[key], dtype=float)
        if not np.all(np.isfinite(values)):
            issues.append(f"{label}: non-finite values in {key}")
        if np.min(values) < -tolerance * max(1.0, population):
            issues.append(f"{label}: negative values in {key} (min {np.min(values):.4g})")

    total = sum(np.asarray(result[key], dtype=float) for key in keys)
    deviation = float(np.max(np.abs(total - population)))
    if deviation > tolerance * max(1.0, population) * 100:
        issues.append(f"{label}: compartments deviate from N by up to {deviation:.4g}")

    for issue in issues:
        logger.warning("Consistency check: %s", issue)
    return issues
