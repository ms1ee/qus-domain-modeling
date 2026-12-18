"""System parameters and JSON persistence helpers.

Parameters can be overridden by a JSON configuration file. The simulation
state (funds, riders, order history) is saved to a JSON state file.
"""

import json
import logging
import os
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

CONFIG_FILE = "dispatch_config.json"

DEFAULT_PARAMS: Dict[str, Any] = {
    "start_funds": 300,       # funds available when the system starts
    "recruit_threshold": 300,  # funds needed to automatically recruit a rider
    "rider_cost": 300,        # funds deducted when a rider is recruited
    "delivery_fee": 100,      # funds earned for each completed delivery
    "default_speed": 50,      # rider speed in units per tick
    "load_penalty": 100,      # assignment penalty per order already carried
    "state_file": "dispatch_state.json",
}

_PARAMS: Dict[str, Any] = dict(DEFAULT_PARAMS)


def load_config(path: str = CONFIG_FILE) -> Dict[str, Any]:
    """Load system parameters from a JSON file, falling back to defaults.

    Only known keys with the correct value type are accepted. Invalid
    entries are ignored and a warning is logged.

    Args:
        path: Path of the JSON configuration file.

    Returns:
        A copy of the parameter dictionary currently in effect.
    """
    if not os.path.exists(path):
        logger.info("Config file %s not found; using defaults", path)
        return dict(_PARAMS)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s (%s); using defaults", path, exc)
        return dict(_PARAMS)
    if not isinstance(data, dict):
        logger.warning("Config %s must contain a JSON object; using defaults", path)
        return dict(_PARAMS)
    for key, default in DEFAULT_PARAMS.items():
        if key not in data:
            continue
        value = data[key]
        if type(value) is not type(default):
            logger.warning("Config key %s has wrong type; ignored", key)
            continue
        if key == "default_speed" and value <= 0:
            logger.warning("default_speed must be positive; ignored")
            continue
        _PARAMS[key] = value
    return dict(_PARAMS)


def get_param(name: str) -> Any:
    """Return the value of a system parameter.

    Args:
        name: Parameter name, e.g. ``"default_speed"``.

    Returns:
        The current parameter value.

    Raises:
        KeyError: If the parameter does not exist.
    """
    return _PARAMS[name]


def get_all_params() -> Dict[str, Any]:
    """Return a copy of all system parameters.

    Returns:
        Dictionary of parameter names to values.
    """
    return dict(_PARAMS)


def save_state(path: str, data: Dict[str, Any]) -> bool:
    """Write the simulation snapshot to a JSON file atomically.

    Args:
        path: Destination file path.
        data: JSON-serialisable snapshot dictionary.

    Returns:
        True when the file was written successfully, otherwise False.
    """
    temp_path = path + ".tmp"
    try:
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(temp_path, path)
        return True
    except (OSError, TypeError, ValueError) as exc:
        logger.error("Failed to save state to %s: %s", path, exc)
        return False


def load_state(path: str) -> Optional[Dict[str, Any]]:
    """Read a previously saved simulation snapshot.

    Args:
        path: Path of the JSON state file.

    Returns:
        The decoded dictionary, or None when the file is missing or invalid.
    """
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Failed to load state from %s: %s", path, exc)
        return None
    return data if isinstance(data, dict) else None
