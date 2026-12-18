"""Default system parameters and optional JSON configuration loading."""

import json
import logging
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 300,   # funds available at startup
    "rider_cost": 300,      # funds required (and consumed) to recruit one rider
    "rider_speed": 50,      # movement speed in map units per tick
    "delivery_fee": 100,    # income credited to the system per delivered order
    "load_penalty": 200,    # assignment score penalty per already-assigned order
}

_POSITIVE_KEYS = ("rider_cost", "rider_speed")


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Build the system configuration.

    Starts from ``DEFAULT_CONFIG`` and overrides known integer keys with values
    from the JSON file at ``path`` when it is provided and readable. Invalid
    files are logged and the defaults are used instead.

    Args:
        path: Optional path to a JSON file containing configuration overrides.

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

    for key, default in DEFAULT_CONFIG.items():
        if key not in data:
            continue
        try:
            value = int(data[key])
        except (TypeError, ValueError):
            logger.error("Configuration key %s must be an integer; ignored", key)
            continue
        if key in _POSITIVE_KEYS and value <= 0:
            logger.error("Configuration key %s must be positive; ignored", key)
            continue
        config[key] = value
    logger.info("Loaded configuration from %s", path)
    return config
