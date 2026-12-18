"""System configuration handling.

Parameters can be customised with a JSON configuration file.  Unknown keys
are ignored and invalid files fall back to the defaults with a warning.
"""

import copy
import json
import logging
import os

import globalvar

logger = logging.getLogger("dispatch.config")

DEFAULT_CONFIG = {
    "start_funds": 1000,
    "recruit_cost": 300,
    "recruit_threshold": 300,
    "rider_speed": 10,
    "spawn_x": 435,
    "spawn_y": 385,
    "map_size": 800,
    "cell_size": 100,
    "log_level": "WARNING",
}


def load_config(path=None):
    """Load configuration values from a JSON file merged over the defaults.

    Args:
        path: Optional path to a JSON file containing a dictionary of
            overrides.

    Returns:
        A new dictionary with all configuration keys.
    """
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    if path is None:
        return cfg
    if not os.path.exists(path):
        logger.warning("Configuration file %s not found; using defaults.", path)
        return cfg
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration root must be a JSON object")
    except (OSError, ValueError) as exc:
        logger.warning("Invalid configuration file %s (%s); using defaults.", path, exc)
        return cfg
    for key, default_value in DEFAULT_CONFIG.items():
        if key not in data:
            continue
        value = data[key]
        if isinstance(default_value, int) and isinstance(value, int) and not isinstance(value, bool):
            cfg[key] = value
        elif isinstance(default_value, str) and isinstance(value, str):
            cfg[key] = value
        else:
            logger.warning("Ignoring configuration key %s with invalid type.", key)
    return cfg


def save_config(path, cfg):
    """Write a configuration dictionary to a JSON file.

    Args:
        path: Destination file path.
        cfg: Configuration dictionary to write.
    """
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(cfg, handle, indent=2)


def setting(key):
    """Return a configuration value from the active system configuration.

    Args:
        key: Configuration key name.

    Returns:
        The active value, or the default value when not configured.
    """
    current = globalvar.get_value("config", {}) or {}
    if key in current:
        return current[key]
    return DEFAULT_CONFIG[key]
