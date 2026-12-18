"""System parameters and JSON persistence helpers."""

import copy
import json
import logging
import os

logger = logging.getLogger("dispatch.config")

DEFAULT_CONFIG = {
    "initial_funds": 300,
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "delivery_fee": 100,
    "rider_speed": 50,
    "state_file": "dispatch_state.json",
}


def load_config(path=None) -> dict:
    """Load system parameters from a JSON file, falling back to defaults.

    Unknown keys are ignored. Invalid files are logged and defaults are used.

    Args:
        path: Path to a JSON configuration file. May be None or missing.

    Returns:
        A dictionary containing all configuration keys.
    """
    settings = copy.deepcopy(DEFAULT_CONFIG)
    if not path or not os.path.exists(path):
        return settings
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration root must be a JSON object")
        for key in DEFAULT_CONFIG:
            if key in data:
                settings[key] = data[key]
    except (OSError, ValueError) as exc:
        logger.error("Could not load configuration %s: %s", path, exc)
    return settings


def save_state(path: str, data: dict) -> None:
    """Write a JSON snapshot of system state to path.

    Args:
        path: Destination file path.
        data: JSON-serializable dictionary.

    Raises:
        OSError: If the file cannot be written.
    """
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    logger.info("State saved to %s", path)
