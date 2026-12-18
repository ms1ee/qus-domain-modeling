"""Shared utilities: logging, file writing, JSON export and consistency checks."""

import json
import logging
from pathlib import Path

import numpy as np


def setup_logger(name="epidemic", level=logging.INFO):
    """Return a configured logger that writes to stderr once."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
        )
        logger.addHandler(handler)
    logger.setLevel(level)
    return logger


def ensure_dir(path):
    """Create a directory (and parents) if needed and return it as a Path."""
    directory = Path(path)
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def write_text(path, text):
    """Write UTF-8 text to ``path``, creating parent directories."""
    target = Path(path)
    ensure_dir(target.parent)
    target.write_text(text, encoding="utf-8")
    return target


def _json_default(obj):
    """JSON serializer for numpy and other non-standard objects."""
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    return str(obj)


def save_json(obj, path):
    """Serialize ``obj`` as pretty JSON into ``path``."""
    text = json.dumps(obj, indent=2, ensure_ascii=False, default=_json_default)
    return write_text(path, text)


def check_finite_and_non_negative(arrays, tol=-1e-9):
    """Return a list of issues for arrays with NaN/inf or negative values."""
    issues = []
    for name, values in arrays.items():
        arr = np.asarray(values, dtype=float)
        if not np.all(np.isfinite(arr)):
            issues.append(f"{name} contains non-finite values")
        elif arr.size and np.min(arr) < tol:
            issues.append(f"{name} has negative values (min={np.min(arr):.3g})")
    return issues


def check_conservation(arrays, total, rel_tol=1e-6):
    """Return issues if the compartments do not sum to ``total`` at every time."""
    stacked = np.sum([np.asarray(v, dtype=float) for v in arrays.values()], axis=0)
    deviation = float(np.max(np.abs(stacked - total)))
    if deviation > rel_tol * max(abs(total), 1.0):
        return [f"compartment sum deviates from {total} by up to {deviation:.3g}"]
    return []
