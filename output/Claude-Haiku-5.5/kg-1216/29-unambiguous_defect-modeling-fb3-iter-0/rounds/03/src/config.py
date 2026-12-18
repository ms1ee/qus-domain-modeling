"""Configuration handling for the dispatch simulator.

Settings are read from a JSON file (``config.json`` by default, overridable
through the ``DISPATCH_CONFIG_FILE`` environment variable). Missing or invalid
entries fall back to the built-in defaults.
"""

import json
import logging
import os

from grid import PLAN_STEP

logger = logging.getLogger(__name__)

DEFAULT_SETTINGS = {
    "initial_funds": 1000,
    "recruitment_cost": 100,
    "min_riders": 2,
    "max_riders": 10,
    "rider_speed": 10,
    "max_orders_per_rider": 3,
    "load_penalty": 300,
    "log_file": "dispatch.log",
    "state_file": "simulation_state.json",
}

CONFIG_ENV_VAR = "DISPATCH_CONFIG_FILE"
DEFAULT_CONFIG_FILE = "config.json"

_settings = None


def load_settings(path=None):
    """Load settings from the JSON configuration file.

    Unknown keys and values of the wrong type are ignored with a warning.
    Rider speed must be a positive multiple of ``PLAN_STEP`` so that riders
    stay on the path-planning lattice; otherwise it is reset to the default.

    Args:
        path: Optional explicit configuration file path.

    Returns:
        A copy of the effective settings dictionary.
    """
    global _settings
    settings = dict(DEFAULT_SETTINGS)
    config_path = path or os.environ.get(CONFIG_ENV_VAR, DEFAULT_CONFIG_FILE)

    if os.path.isfile(config_path):
        data = {}
        try:
            with open(config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Could not read configuration %s: %s", config_path, exc)
        if isinstance(data, dict):
            for key, value in data.items():
                if key not in DEFAULT_SETTINGS:
                    logger.warning("Unknown setting %r ignored", key)
                    continue
                expected = type(DEFAULT_SETTINGS[key])
                if isinstance(value, expected) and not isinstance(value, bool):
                    settings[key] = value
                else:
                    logger.warning("Setting %r has invalid type; using default", key)

    if settings["rider_speed"] <= 0 or settings["rider_speed"] % PLAN_STEP != 0:
        logger.warning("rider_speed must be a positive multiple of %d; using %d",
                       PLAN_STEP, DEFAULT_SETTINGS["rider_speed"])
        settings["rider_speed"] = DEFAULT_SETTINGS["rider_speed"]
    if settings["min_riders"] > settings["max_riders"]:
        settings["min_riders"] = settings["max_riders"]

    _settings = settings
    return dict(settings)


def get_setting(key):
    """Return a single configuration value, loading defaults if needed.

    Args:
        key: Name of the setting.

    Returns:
        The configured value.

    Raises:
        KeyError: If the setting does not exist.
    """
    if _settings is None:
        load_settings()
    return _settings[key]
