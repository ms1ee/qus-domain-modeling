"""Default system parameters and optional JSON configuration loading.

The JSON configuration file may contain system parameters (the known keys in
``DEFAULT_CONFIG``), rider information and order history. Known parameters are
validated; every other entry is preserved unchanged so that the full file
content remains available through the configuration dictionary.
"""

import json
import logging
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 300,   # funds available at startup
    "rider_cost": 300,      # funds required (and consumed) to recruit one rider
    "rider_speed": 1,       # movement speed in map units per tick
    "delivery_fee": 100,    # income credited to the system per delivered order
    "load_penalty": 200,    # assignment score penalty per already-assigned order
}

_POSITIVE_KEYS = ("rider_cost", "rider_speed")


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Build the system configuration.

    Starts from ``DEFAULT_CONFIG`` and overrides known integer keys with values
    from the JSON file at ``path``. Any other entries in the file (for example
    rider or order-history data) are copied into the result as they are.
    Invalid files are logged and the defaults are used instead.

    Args:
        path: Optional path to a JSON file containing configuration data.

    Returns:
        A new dictionary with the effective configuration.
    """
    config: Dict[str, Any] = dict(DEFAULT_CONFIG)
    if path is None:
        return config

    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        logger.warning("Configuration file %s not found; using defaults", path)
        return config
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read configuration %s: %s", path, exc)
        return config

    if not isinstance(data, dict):
        logger.error("Configuration %s must contain a JSON object", path)
        return config

    for key, value in data.items():
        if key not in DEFAULT_CONFIG:
            config[key] = value
            continue
        try:
            number = int(value)
        except (TypeError, ValueError):
            logger.error("Configuration key %s must be an integer; ignored", key)
            continue
        if key in _POSITIVE_KEYS and number <= 0:
            logger.error("Configuration key %s must be positive; ignored", key)
            continue
        config[key] = number
    logger.info("Loaded configuration from %s", path)
    return config
