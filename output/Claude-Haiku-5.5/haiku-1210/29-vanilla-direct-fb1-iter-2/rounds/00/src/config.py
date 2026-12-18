"""System parameter defaults and JSON configuration loading."""

import json
import logging
import os
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, int] = {
    "initial_funds": 1000,
    "recruit_cost": 300,
    "recruit_min_funds": 300,
    "rider_speed": 10,
    "max_order_ticks": 5000,
}

DEFAULT_CONFIG_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "config.json"
)


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Load system parameters from a JSON file, falling back to defaults.

    Unknown keys and invalid values are ignored with a warning. A missing
    or unreadable file results in the default configuration.

    Args:
        path: Path to the JSON configuration file. Defaults to
            ``config.json`` next to this module.

    Returns:
        A dictionary containing every known configuration parameter.
    """
    config: Dict[str, Any] = dict(DEFAULT_CONFIG)
    if path is None:
        path = DEFAULT_CONFIG_FILE
    if not os.path.exists(path):
        logger.info("Config file %s not found; using defaults.", path)
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s: %s", path, exc)
        return config
    if not isinstance(data, dict):
        logger.warning("Config %s must contain a JSON object.", path)
        return config
    for key, value in data.items():
        if key not in DEFAULT_CONFIG:
            logger.warning("Ignoring unknown config key: %s", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            logger.warning("Ignoring invalid value for %s: %r", key, value)
            continue
        config[key] = value
    return config
