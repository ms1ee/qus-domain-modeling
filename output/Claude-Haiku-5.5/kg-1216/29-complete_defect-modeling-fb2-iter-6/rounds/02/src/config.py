"""System parameter defaults and JSON configuration loading."""

import json
import logging
import os
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

CONFIG_FILE = "config.json"
STATE_FILE = "state.json"

DEFAULT_CONFIG: Dict[str, int] = {
    "initial_funds": 300,      # funds at startup
    "recruit_threshold": 300,  # funds needed to recruit a rider
    "rider_hire_cost": 300,    # funds consumed by recruiting a rider
    "rider_speed": 10,         # units per tick
    "delivery_revenue": 200,   # funds earned per delivered order
    "load_penalty": 100,       # distance penalty per active order when assigning
}


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Load system parameters from a JSON file, falling back to defaults.

    Unknown keys and non-integer values are ignored with a warning.

    Args:
        path: Path to the JSON configuration file. Defaults to ``config.json``.

    Returns:
        A dictionary containing every key of ``DEFAULT_CONFIG``.
    """
    config = dict(DEFAULT_CONFIG)
    file_path = path or CONFIG_FILE
    if not os.path.exists(file_path):
        return config
    try:
        with open(file_path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        logger.warning("Could not read config '%s': %s", file_path, exc)
        return config
    if not isinstance(data, dict):
        logger.warning("Config '%s' must contain a JSON object", file_path)
        return config
    for key, value in data.items():
        if key not in DEFAULT_CONFIG:
            logger.warning("Ignoring unknown config key '%s'", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            logger.warning("Ignoring invalid value for '%s': %r", key, value)
            continue
        config[key] = value
    return config
