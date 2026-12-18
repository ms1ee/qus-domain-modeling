"""Shared helpers: logging, file-system utilities, text/JSON I/O and small type checks."""

from __future__ import annotations

import json
import logging
import math
import numbers
import os
import shutil
from datetime import datetime

LOGGER_NAME = "epidemic_models"


def get_logger(name: str = LOGGER_NAME) -> logging.Logger:
    """Return a configured logger; a stream handler is attached only once."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
        )
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


logger = get_logger()


def ensure_dir(path: str) -> str:
    """Create a directory (and parents) if it does not exist and return it."""
    os.makedirs(path, exist_ok=True)
    return path


def backup_if_exists(path: str) -> str | None:
    """Copy an existing file into a timestamped backup folder (version management)."""
    if not os.path.isfile(path):
        return None
    backup_dir = ensure_dir(
        os.path.join(os.path.dirname(os.path.abspath(path)), "backup")
    )
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = os.path.join(backup_dir, f"{stamp}_{os.path.basename(path)}")
    shutil.copy2(path, target)
    return target


def save_text(path: str, text: str, backup: bool = False) -> str:
    """Write text (UTF-8) to path, optionally backing up the previous version."""
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    if backup:
        backup_if_exists(path)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


def save_json(path: str, data) -> str:
    """Serialize data as indented JSON."""
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
    return path


def load_json(path: str):
    """Load a JSON file and return the parsed object."""
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def is_real_number(value) -> bool:
    """True for finite real numbers (bool excluded)."""
    return (
        isinstance(value, numbers.Real)
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )
