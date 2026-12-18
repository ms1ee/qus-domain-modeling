"""Data management: directory setup, JSON configuration, backups and output files.

Covers the data management requirements of PRD sections 2.6 and 3.3.
"""

import copy
import json
import logging
import shutil
from datetime import datetime
from pathlib import Path

from config import (
    BACKUP_DIR,
    CONFIG_DIR,
    DATA_DIR,
    DEFAULT_CONFIG,
    DEFAULT_CONFIG_PATH,
    FRAME_DIR,
    IMAGE_DIR,
    OUTPUT_DIR,
    PROCESSED_DATA_DIR,
    REPORT_DIR,
    RESULTS_DIR,
)

LOGGER = logging.getLogger(__name__)


def ensure_output_dirs():
    """Create every directory used by the program."""
    for directory in (DATA_DIR, BACKUP_DIR, CONFIG_DIR, OUTPUT_DIR,
                      IMAGE_DIR, FRAME_DIR, PROCESSED_DATA_DIR,
                      RESULTS_DIR, REPORT_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def load_config_file(path=DEFAULT_CONFIG_PATH):
    """Load a JSON configuration merged over the built-in defaults.

    A missing or unreadable file is not fatal: defaults are returned.
    """
    merged = copy.deepcopy(DEFAULT_CONFIG)
    source = Path(path)
    if not source.exists():
        LOGGER.info("No configuration file at %s; using defaults", source)
        return merged
    try:
        with source.open("r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.warning("Could not read configuration %s (%s); using defaults",
                       source, exc)
        return merged
    if not isinstance(loaded, dict):
        LOGGER.warning("Configuration %s is not a JSON object; using defaults",
                       source)
        return merged
    for section, values in loaded.items():
        if isinstance(values, dict) and isinstance(merged.get(section), dict):
            merged[section].update(values)
        else:
            merged[section] = values
    return merged


def save_config_file(config, path=DEFAULT_CONFIG_PATH):
    """Write a configuration dictionary to a JSON file and return its path."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)
    return target


def backup_file(path):
    """Copy a data file into the backup folder with a time stamp.

    Returns the backup path, or None when the source does not exist or the
    copy fails.
    """
    source = Path(path)
    if not source.exists():
        LOGGER.warning("Cannot back up missing file %s", source)
        return None
    try:
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        target = BACKUP_DIR / f"{source.stem}_{stamp}{source.suffix}"
        shutil.copy2(source, target)
        LOGGER.info("Backed up %s to %s", source, target)
        return target
    except OSError as exc:
        LOGGER.error("Backup of %s failed: %s", source, exc)
        return None


def write_text_mirrored(text, paths):
    """Write the same text to several paths and return the written paths."""
    written = []
    for path in paths:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        LOGGER.info("Wrote %s", target)
        written.append(target)
    return written


def save_csv(frame, path):
    """Save a pandas DataFrame as CSV and return the path."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(target, index=False)
    LOGGER.info("Wrote %s", target)
    return target
