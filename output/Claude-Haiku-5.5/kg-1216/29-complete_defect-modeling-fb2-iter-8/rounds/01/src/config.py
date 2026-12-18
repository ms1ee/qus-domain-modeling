"""Configuration loading and saving for the simulator.

System parameters are stored in a JSON configuration file. Missing or invalid
entries fall back to the defaults defined in ``DEFAULT_CONFIG``.
"""

import copy
import json
import logging
import os

import globalvar

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "rider_speed": 1,             # map units per tick
    "rider_hire_threshold": 300,  # funds needed to recruit a rider
    "rider_hire_cost": 300,       # funds spent when a rider is recruited
    "order_income": 100,          # funds earned for each accepted order
    "max_orders_per_rider": 3,    # maximum queued orders per rider
    "load_penalty": 100,          # distance penalty per queued order
    "data_file": "delivery_state.json",
}

DEFAULT_CONFIG_PATH = "config.json"


def load_config(path=None):
    """Load configuration parameters from a JSON file.

    Args:
        path (str | None): Path to the JSON file. Defaults to
            ``DEFAULT_CONFIG_PATH``.

    Returns:
        dict: The merged configuration dictionary.
    """
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    path = path or DEFAULT_CONFIG_PATH
    if not os.path.exists(path):
        logger.info("No configuration file at %s; using defaults", path)
        return cfg
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read configuration %s: %s", path, exc)
        return cfg
    if not isinstance(data, dict):
        logger.warning("Configuration %s must contain a JSON object", path)
        return cfg

    for key, value in data.items():
        if key not in DEFAULT_CONFIG:
            logger.warning("Ignoring unknown configuration key '%s'", key)
            continue
        if key == "data_file":
            cfg[key] = str(value)
            continue
        try:
            cfg[key] = int(value)
        except (TypeError, ValueError):
            logger.warning("Invalid value for '%s': %r; using default", key, value)

    if cfg["rider_speed"] <= 0:
        logger.warning("rider_speed must be positive; using default")
        cfg["rider_speed"] = DEFAULT_CONFIG["rider_speed"]
    return cfg


def save_config(config, path=None):
    """Write configuration parameters to a JSON file.

    Args:
        config (dict): Configuration dictionary to persist.
        path (str | None): Destination path. Defaults to ``DEFAULT_CONFIG_PATH``.

    Returns:
        str: The path that was written.
    """
    path = path or DEFAULT_CONFIG_PATH
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2)
    logger.info("Configuration saved to %s", path)
    return path


def current_config():
    """Return the configuration currently active in the global store.

    Returns:
        dict: The active configuration, or the defaults if none is set.
    """
    cfg = globalvar.get_value("config")
    if not cfg:
        return copy.deepcopy(DEFAULT_CONFIG)
    return cfg
