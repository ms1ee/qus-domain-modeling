"""System configuration loading and JSON persistence helpers."""

import json
import logging
import os

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "initial_funds": 300,
    "hire_threshold": 300,
    "hire_cost": 300,
    "delivery_fee": 100,
    "rider_speed": 100,
    "max_riders": 20,
    "max_orders_per_rider": 3,
    "load_penalty": 100,
    "state_file": None,
    "log_file": None,
}

_current = dict(DEFAULT_CONFIG)


def load_config(path=None):
    """Load configuration from a JSON file and make it the active config.

    Unknown keys are ignored with a warning. Missing keys keep their
    default values. If ``path`` is None or does not exist, defaults are used.

    Args:
        path: Optional path to a JSON configuration file.

    Returns:
        dict: The merged active configuration.

    Raises:
        ValueError: If the file exists but does not contain a JSON object.
    """
    global _current
    cfg = dict(DEFAULT_CONFIG)
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration file must contain a JSON object")
        for key, value in data.items():
            if key in DEFAULT_CONFIG:
                cfg[key] = value
            else:
                logger.warning("Ignoring unknown configuration key %r", key)
        logger.info("Configuration loaded from %s", path)
    _current = cfg
    return cfg


def get_config():
    """Return the active configuration dictionary."""
    return _current


def save_json(path, data):
    """Write ``data`` as pretty-printed JSON to ``path``.

    Args:
        path: Destination file path.
        data: JSON-serialisable object.
    """
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    logger.info("Data saved to %s", path)
