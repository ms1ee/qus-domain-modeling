"""System configuration defaults and JSON file helpers."""

import json
import logging
import os

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "initial_funds": 0,
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "order_fee": 100,
    "rider_speed": 50,
}


def load_config(path=None):
    """Load system parameters from a JSON file, merged with the defaults.

    Missing files, unreadable files and invalid values fall back to the
    defaults and are reported through the logging module.

    Args:
        path: Optional path to a JSON configuration file.

    Returns:
        Dictionary of configuration values.
    """
    config = dict(DEFAULT_CONFIG)
    if path is None:
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        logger.warning("Config file %s not found; using defaults", path)
        return config
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Cannot read config file %s: %s", path, exc)
        return config

    if not isinstance(data, dict):
        logger.error("Config file %s must contain a JSON object", path)
        return config

    for key, default in DEFAULT_CONFIG.items():
        if key not in data:
            continue
        try:
            value = int(data[key])
        except (TypeError, ValueError):
            logger.warning("Invalid value for %s; using %s", key, default)
            continue
        if key == "rider_speed" and value <= 0:
            logger.warning("rider_speed must be positive; using %s", default)
            continue
        config[key] = value
    return config


def save_json(path, data):
    """Write ``data`` to ``path`` as JSON using an atomic replace.

    Args:
        path: Destination file path.
        data: JSON-serialisable object.

    Raises:
        OSError: If the file cannot be written.
    """
    temp_path = f"{path}.tmp"
    with open(temp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    os.replace(temp_path, path)
