"""Configuration loading and saving (JSON-based system parameters)."""

import json
import logging
import os
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, int] = {
    "initial_funds": 2000,
    "recruitment_cost": 200,
    "max_riders": 10,
    "delivery_fee": 80,
}


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Load system parameters from a JSON file, falling back to defaults.

    Args:
        path: Optional path to a JSON object of configuration values.

    Returns:
        A dictionary containing every key of DEFAULT_CONFIG.
    """
    config: Dict[str, Any] = dict(DEFAULT_CONFIG)
    if not path:
        return config
    if not os.path.exists(path):
        logger.warning("Config file %s not found; using defaults.", path)
        return config
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s (%s); using defaults.", path, exc)
        return config
    if not isinstance(data, dict):
        logger.warning("Config %s must contain a JSON object; using defaults.", path)
        return config
    for key in DEFAULT_CONFIG:
        if key not in data:
            continue
        value = data[key]
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            config[key] = value
        else:
            logger.warning("Ignoring invalid config value for %s: %r", key, value)
    return config


def save_config(path: str, config: Dict[str, Any]) -> None:
    """Write configuration values to ``path`` as JSON.

    Args:
        path: Destination file path.
        config: Configuration dictionary to persist.
    """
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(config, fh, indent=2)
