"""File storage helpers for raw, processed, result and configuration data.

Formats:
    raw data        Excel (read by data_processing)
    processed data  plain text (one value per line)
    result data     CSV
    configuration   JSON
    reports         plain text
"""

import json
import logging
import shutil
from datetime import datetime
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)


def ensure_dir(path):
    """Create a directory (including parents) and return it as a Path."""
    folder = Path(path)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def save_array_txt(path, values, header=""):
    """Save a 1-D numeric array as a text file with one value per line."""
    target = Path(path)
    ensure_dir(target.parent)
    data = np.asarray(values, dtype=float).ravel()
    if data.size == 0:
        raise ValueError(f"refusing to write empty array to {target}")
    if not np.all(np.isfinite(data)):
        raise ValueError(f"array for {target} contains non-finite values")
    np.savetxt(str(target), data, fmt="%.6f", header=header)
    return target


def save_csv(df, path):
    """Write a pandas DataFrame to CSV (UTF-8, no index)."""
    target = Path(path)
    ensure_dir(target.parent)
    df.to_csv(str(target), index=False, encoding="utf-8")
    return target


def write_text(path, text):
    """Write a text string to a UTF-8 file, creating parent folders."""
    target = Path(path)
    ensure_dir(target.parent)
    target.write_text(text, encoding="utf-8")
    return target


def _json_default(obj):
    """Convert numpy and pathlib objects into JSON-serialisable values."""
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, Path):
        return str(obj)
    raise TypeError(f"object of type {type(obj).__name__} is not JSON serialisable")


def save_json(obj, path):
    """Save a configuration object as indented JSON."""
    target = Path(path)
    ensure_dir(target.parent)
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(obj, handle, indent=2, ensure_ascii=False, default=_json_default)
    return target


def load_json(path):
    """Load a JSON configuration file; raises ValueError on malformed content."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot load JSON file {path}: {exc}") from exc


def backup_file(path, backup_dir):
    """Copy a file into backup_dir with a timestamp suffix.

    Returns the backup Path, or None when the source does not exist or the
    copy fails (the failure is logged and does not stop the program).
    """
    source = Path(path)
    if not source.is_file():
        logger.warning("backup skipped, file not found: %s", source)
        return None
    try:
        ensure_dir(backup_dir)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        target = Path(backup_dir) / f"{source.stem}_{stamp}{source.suffix}"
        shutil.copy2(str(source), str(target))
        return target
    except OSError as exc:
        logger.error("backup failed for %s: %s", source, exc)
        return None
