"""System configuration defaults and JSON configuration loading.

Parameters can be customised by placing a JSON object in ``config.json``
(or any path passed to :func:`load_config`). Unknown keys are ignored and
invalid values fall back to the defaults.
"""

import copy
import json
import logging
import os
from typing import Any, Dict

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = "config.json"

DEFAULT_SETTINGS: Dict[str, Any] = {
    "initial_funds": 2000,
    "recruit_cost": 300,
    "max_riders": 10,
    "delivery_fee": 50,
    "load_penalty": 150,
    "blocked_limit": 3,
    "rider_speeds": [50, 75, 100],
    "grid_size": 800,
    "cell_size": 100,
}

_POSITIVE_INT_KEYS = (
    "recruit_cost",
    "max_riders",
    "blocked_limit",
    "grid_size",
    "cell_size",
)


def load_config(path: str = DEFAULT_CONFIG_PATH) -> Dict[str, Any]:
    """Load system settings from a JSON file, merged over the defaults.

    Args:
        path: Location of the JSON configuration file.

    Returns:
        A new dictionary containing the effective settings.
    """
    settings = copy.deepcopy(DEFAULT_SETTINGS)
    if not os.path.exists(path):
        logger.info("No configuration file at %s; using defaults.", path)
        return settings
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read %s (%s); using defaults.", path, exc)
        return settings
    if not isinstance(data, dict):
        logger.warning("Configuration root must be an object; using defaults.")
        return settings

    for key, value in data.items():
        if key not in settings:
            logger.warning("Ignoring unknown configuration key '%s'.", key)
            continue
        if key in _POSITIVE_INT_KEYS or key in ("initial_funds",
                                                "delivery_fee",
                                                "load_penalty"):
            if isinstance(value, bool) or not isinstance(value, int):
                logger.warning("Configuration '%s' must be an integer.", key)
                continue
            if key in _POSITIVE_INT_KEYS and value <= 0:
                logger.warning("Configuration '%s' must be positive.", key)
                continue
        elif key == "rider_speeds":
            if (not isinstance(value, list) or not value or
                    not all(isinstance(v, int) and v > 0 for v in value)):
                logger.warning("'rider_speeds' must be a list of positive ints.")
                continue
        settings[key] = value
    return settings
