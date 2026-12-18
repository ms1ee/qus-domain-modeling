"""Configuration defaults and loading for the dispatch simulator.

Parameters can be overridden through a JSON file (``dispatch_config.json``
in the working directory by default). Invalid entries fall back to defaults
and a warning is logged.
"""

import json
import logging
import os

import globalvar

LOGGER = logging.getLogger("dispatch")

DEFAULT_CONFIG_PATH = "dispatch_config.json"

DEFAULT_CONFIG = {
    "initial_funds": 10000,
    "rider_recruitment_cost": 500,
    "operating_cost_per_rider_per_tick": 1,
    "max_riders": 20,
    "rider_speed": 10,
    "max_orders_per_rider": 3,
    "load_penalty": 150,
    "state_file": "dispatch_state.json",
}

_NON_NEGATIVE_KEYS = {"operating_cost_per_rider_per_tick"}


def load_config(path=None):
    """Load configuration values from a JSON file with safe fallbacks.

    Args:
        path: Optional path to a JSON configuration file. Defaults to
            :data:`DEFAULT_CONFIG_PATH`.

    Returns:
        A new dictionary containing every key of :data:`DEFAULT_CONFIG`.
    """
    config = dict(DEFAULT_CONFIG)
    path = path or DEFAULT_CONFIG_PATH
    if not os.path.isfile(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        LOGGER.warning("Could not read config %s (%s); using defaults.", path, exc)
        return config
    if not isinstance(data, dict):
        LOGGER.warning("Config %s must contain a JSON object; using defaults.", path)
        return config

    for key, default in DEFAULT_CONFIG.items():
        if key not in data:
            continue
        value = data[key]
        if key == "state_file":
            if isinstance(value, str) and value:
                config[key] = value
            else:
                LOGGER.warning("Invalid value for %s; using default.", key)
            continue
        if not isinstance(value, int) or isinstance(value, bool):
            LOGGER.warning("Invalid value for %s; using default.", key)
            continue
        if key in _NON_NEGATIVE_KEYS and value < 0:
            LOGGER.warning("Negative value for %s; using default.", key)
            continue
        if key not in _NON_NEGATIVE_KEYS and key != "initial_funds" and value <= 0:
            LOGGER.warning("Non-positive value for %s; using default.", key)
            continue
        config[key] = value
    return config


def setting(key):
    """Return a configuration value from the active configuration.

    The active configuration is stored in the global variable store under
    the key ``"config"``. If it is not set, :data:`DEFAULT_CONFIG` is used.

    Args:
        key: Name of the configuration parameter.

    Returns:
        The configured value for ``key``.
    """
    config = globalvar.get_value("config")
    if not isinstance(config, dict):
        config = DEFAULT_CONFIG
    return config.get(key, DEFAULT_CONFIG[key])
