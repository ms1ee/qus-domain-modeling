"""System parameter configuration backed by an optional JSON file."""

import json
import logging
import os

import globalvar

logger = logging.getLogger("dispatch.config")

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 500,
    "rider_speed": 20,
    "start_position": [400, 400],
    "state_file": "dispatch_state.json",
    "log_level": "WARNING",
}


def load_config(path=None):
    """Load configuration, merging a JSON file over the defaults.

    Args:
        path: Optional path to a JSON configuration file. Missing or invalid
            files fall back to the defaults with a logged warning.

    Returns:
        A new dictionary with all configuration keys.
    """
    config = dict(DEFAULT_CONFIG)
    config["start_position"] = list(DEFAULT_CONFIG["start_position"])
    if not path:
        return config
    if not os.path.exists(path):
        logger.warning("config file %s not found; using defaults", path)
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            overrides = json.load(handle)
        if not isinstance(overrides, dict):
            raise ValueError("configuration must be a JSON object")
        config.update(overrides)
    except (OSError, ValueError) as exc:
        logger.warning("invalid config file %s (%s); using defaults",
                       path, exc)
    return config


def apply_config(config):
    """Push configuration values into the global variable store.

    Must be called after ``init_system()`` since that resets the store.

    Args:
        config: Dictionary as returned by ``load_config``.
    """
    globalvar.set_value("funds", int(config["initial_funds"]))
    globalvar.set_value("recruit_threshold", int(config["recruit_threshold"]))
    globalvar.set_value("recruit_cost", int(config["recruit_cost"]))
    globalvar.set_value("rider_speed", int(config["rider_speed"]))
    start = config["start_position"]
    globalvar.set_value("start_position", (int(start[0]), int(start[1])))
