"""System parameter defaults and JSON configuration loading.

A JSON configuration file (``dispatch_config.json`` by default) may override
any of the parameters defined in ``DEFAULT_CONFIG``. Missing or invalid files
fall back to the defaults and log a warning.
"""

import json
import logging
import os
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

CONFIG_FILE = "dispatch_config.json"
STATE_FILE = "dispatch_state.json"
LOG_FILE = "dispatch.log"

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 1000,
    "recruit_cost": 300,
    "recruit_min_funds": 300,
    "rider_speed": 10,
    "rider_start_x": 435,
    "rider_start_y": 385,
    "state_file": STATE_FILE,
}


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Load system parameters, merging JSON overrides onto the defaults.

    Args:
        path: Path to the JSON configuration file. Defaults to CONFIG_FILE.

    Returns:
        A new dictionary containing every key of DEFAULT_CONFIG.
    """
    config = dict(DEFAULT_CONFIG)
    path = path or CONFIG_FILE
    if not os.path.exists(path):
        return config
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s: %s", path, exc)
        return config
    if not isinstance(data, dict):
        logger.warning("Config %s must contain a JSON object", path)
        return config

    for key, default in DEFAULT_CONFIG.items():
        if key not in data:
            continue
        value = data[key]
        if isinstance(default, int) and not isinstance(default, bool):
            try:
                value = int(value)
            except (TypeError, ValueError):
                logger.warning("Invalid value for config key %s; using default", key)
                continue
        config[key] = value
    return config
