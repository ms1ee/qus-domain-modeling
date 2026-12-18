"""Configuration loading and JSON state persistence."""

import json
import logging
import os
from typing import Any, Dict

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = "dispatch_config.json"

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 1000,
    "recruit_cost": 300,
    "recruit_threshold": 300,
    "rider_speed": 10,
    "rider_spawn": [435, 385],
    "max_ticks": 10000,
    "history_length": 100,
}


def load_config(path: str = DEFAULT_CONFIG_PATH) -> Dict[str, Any]:
    """Load system parameters from a JSON file.

    If the file does not exist it is created with the defaults. Unknown keys
    are ignored; malformed files fall back to the defaults.

    Args:
        path: Location of the JSON configuration file.

    Returns:
        A dictionary of system parameters.
    """
    config: Dict[str, Any] = json.loads(json.dumps(DEFAULT_CONFIG))
    if not os.path.exists(path):
        try:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(DEFAULT_CONFIG, fh, indent=2)
        except OSError as exc:
            logger.warning("Could not create default config %s: %s", path, exc)
        return config
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Invalid config %s, using defaults: %s", path, exc)
        return config
    if isinstance(data, dict):
        for key in DEFAULT_CONFIG:
            if key in data:
                config[key] = data[key]
    return config


def save_state(path: str, state: Dict[str, Any]) -> bool:
    """Write the system state (funds, riders, orders, history) to JSON.

    Args:
        path: Destination file.
        state: JSON-serialisable state dictionary.

    Returns:
        True if the file was written successfully.
    """
    try:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(state, fh, indent=2)
        return True
    except (OSError, TypeError, ValueError) as exc:
        logger.error("Failed to save state to %s: %s", path, exc)
        return False
