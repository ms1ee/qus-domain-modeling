"""JSON configuration loading and state persistence."""

import json
import logging
import os

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_FILE = "dispatch_config.json"
DEFAULT_STATE_FILE = "dispatch_state.json"

DEFAULT_CONFIG = {
    "initial_funds": 300,
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "delivery_fee": 100,
    "rider_speed": 100,
    "max_orders_per_rider": 3,
    "load_penalty": 200,
}


def load_config(path=None) -> dict:
    """Load system parameters from a JSON file, falling back to defaults.

    Unknown keys are ignored. Invalid values are reported and replaced with
    defaults so that the system always starts.

    Args:
        path: Path to the JSON file. Defaults to ``dispatch_config.json`` in
            the current directory when None.

    Returns:
        Dictionary of configuration parameters.
    """
    config = dict(DEFAULT_CONFIG)
    target = path or DEFAULT_CONFIG_FILE
    if not os.path.exists(target):
        if path:
            logger.warning("Config file %s not found; using defaults", target)
        return config
    try:
        with open(target, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s (%s); using defaults", target, exc)
        return config
    if not isinstance(data, dict):
        logger.warning("Config %s must contain a JSON object; using defaults", target)
        return config
    for key in DEFAULT_CONFIG:
        if key in data:
            try:
                config[key] = int(data[key])
            except (TypeError, ValueError):
                logger.warning("Invalid value for %s in %s; using default", key, target)
    return config


def save_state(path, data: dict) -> str:
    """Write a JSON snapshot of the system state.

    Args:
        path: Destination file path.
        data: JSON-serialisable state dictionary.

    Returns:
        The path that was written.

    Raises:
        OSError: If the file cannot be written.
    """
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    logger.info("State saved to %s", path)
    return path
