"""JSON persistence for system configuration and state snapshots."""

import json
import logging
import os
from typing import Any, Dict

from system import DEFAULT_CONFIG

logger = logging.getLogger(__name__)


def load_config(path: str) -> Dict[str, Any]:
    """Load system parameters from a JSON file.

    Missing files or malformed content fall back to the defaults.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        A dictionary containing every known configuration key.
    """
    config = dict(DEFAULT_CONFIG)
    if not os.path.exists(path):
        logger.info("Config file %s not found; using defaults", path)
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s: %s", path, exc)
        return config
    if isinstance(data, dict):
        for key in DEFAULT_CONFIG:
            if key in data:
                config[key] = data[key]
    return config


def save_state(path: str, snapshot: Dict[str, Any]) -> str:
    """Write a system snapshot to a JSON file.

    Args:
        path: Destination file path.
        snapshot: Dictionary produced by ``SystemManager.snapshot``.

    Returns:
        Absolute path of the written file.

    Raises:
        OSError: If the file cannot be written.
    """
    absolute = os.path.abspath(path)
    with open(absolute, "w", encoding="utf-8") as handle:
        json.dump(snapshot, handle, indent=2, default=str)
    logger.info("State saved to %s", absolute)
    return absolute
