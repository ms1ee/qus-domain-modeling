"""System parameters with optional JSON configuration overrides."""

import json
import logging
from typing import Any, Dict

logger = logging.getLogger(__name__)

PARAMS: Dict[str, Any] = {
    "rider_speed": 1,             # units per tick
    "recruit_threshold": 300,     # funds needed to recruit a rider
    "recruit_cost": 300,          # funds deducted when a rider is recruited
    "order_fee": 100,             # revenue booked when an order is placed
    "initial_funds": 0,           # funds at system start
    "max_tick_batch": 10000,      # maximum ticks run by one 'tick' command
    "state_file": "dispatch_state.json",  # file written on exit
}


def get_param(name: str) -> Any:
    """Return the value of a system parameter.

    Args:
        name: Parameter name as defined in :data:`PARAMS`.

    Returns:
        The current parameter value.

    Raises:
        KeyError: If the parameter does not exist.
    """
    return PARAMS[name]


def load_config(path: str) -> bool:
    """Load parameter overrides from a JSON configuration file.

    Unknown keys and keys with a mismatched type are ignored with a warning.
    A missing or malformed file keeps the defaults.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        True if the file was read successfully, otherwise False.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        logger.info("No configuration file at %s; using defaults.", path)
        return False
    except (OSError, ValueError) as exc:
        logger.warning("Could not read configuration %s: %s", path, exc)
        return False

    if not isinstance(data, dict):
        logger.warning("Configuration %s must contain a JSON object.", path)
        return False

    for key, value in data.items():
        if key not in PARAMS:
            logger.warning("Unknown configuration key ignored: %s", key)
            continue
        expected_type = type(PARAMS[key])
        if not isinstance(value, expected_type):
            logger.warning("Configuration key %s has wrong type; ignored.", key)
            continue
        PARAMS[key] = value
    return True
