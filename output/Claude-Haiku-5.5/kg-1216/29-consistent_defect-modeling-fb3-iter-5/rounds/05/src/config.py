"""Configuration and state persistence using JSON files.

Settings file keys (all optional integers):
    initial_funds, recruit_threshold, recruit_cost
"""

import json
import logging
import os
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

DEFAULT_SETTINGS: Dict[str, int] = {
    "initial_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 500,
}


def load_settings(path: Optional[str] = None) -> Dict[str, int]:
    """Load system settings from a JSON file, falling back to defaults.

    Args:
        path: Path to the JSON settings file, or None to use defaults.

    Returns:
        A dictionary containing every key from DEFAULT_SETTINGS.
    """
    settings = dict(DEFAULT_SETTINGS)
    if not path:
        return settings
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        logger.warning("Settings file %s not found; using defaults", path)
        return settings
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read settings file %s: %s", path, exc)
        return settings
    if not isinstance(data, dict):
        logger.error("Settings file %s must contain a JSON object", path)
        return settings
    for key in DEFAULT_SETTINGS:
        value = data.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            settings[key] = value
    return settings


def save_state(path: str, system: Any) -> None:
    """Persist system parameters, rider information and order history as JSON.

    The file is written atomically through a temporary file.

    Args:
        path: Destination JSON file.
        system: The SystemManager instance to serialise.
    """
    payload = {
        "system": {
            "funds": system.funds,
            "current_tick": system.current_tick,
            "rider_id_counter": int(
                __import__("globalvar").get_value("rider_id_counter")
            ),
            "is_running": system.is_running,
        },
        "riders": [rider.to_dict() for rider in system.riders],
        "order_history": [order.to_dict() for order in system.order_manager.order_history],
    }
    temp_path = f"{path}.tmp"
    try:
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
        os.replace(temp_path, path)
        logger.info("System state saved to %s", path)
    except OSError as exc:
        logger.error("Failed to save state to %s: %s", path, exc)
