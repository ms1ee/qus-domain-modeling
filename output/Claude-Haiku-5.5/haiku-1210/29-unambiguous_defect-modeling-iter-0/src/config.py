"""System configuration defaults and JSON configuration loading."""

import copy
import json
import logging
import os

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "recruitment_cost": 300,
    "max_riders": 20,
    "delivery_fee": 60,
    "max_orders_per_rider": 3,
    "load_penalty": 150,
    "speeds": [50, 100],
    "state_file": "simulation_state.json",
    "log_level": "WARNING",
}


def _sanitize_speeds(speeds):
    """Return a list of valid speeds (positive multiples of 50).

    Args:
        speeds (list): Candidate speed values.

    Returns:
        list[int]: Sanitized speeds; falls back to ``[50]`` if none are valid.
    """
    valid = []
    for value in speeds:
        try:
            speed = int(value)
        except (TypeError, ValueError):
            continue
        if speed >= 50 and speed % 50 == 0:
            valid.append(speed)
    return valid or [50]


def load_config(path=None):
    """Load system parameters, merging a JSON file over the defaults.

    Args:
        path (str | None): Path to a JSON configuration file. If missing or
            invalid, the defaults are returned.

    Returns:
        dict: The effective configuration dictionary.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if path is None or not os.path.exists(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Failed to read configuration '%s': %s", path, exc)
        return config
    if not isinstance(data, dict):
        logger.error("Configuration file '%s' must contain a JSON object", path)
        return config
    for key, value in data.items():
        if key in config:
            config[key] = value
        else:
            logger.warning("Ignoring unknown configuration key '%s'", key)
    try:
        for key in ("initial_funds", "recruitment_cost", "max_riders",
                    "delivery_fee", "max_orders_per_rider", "load_penalty"):
            config[key] = int(config[key])
    except (TypeError, ValueError) as exc:
        logger.error("Invalid numeric configuration value: %s", exc)
        return copy.deepcopy(DEFAULT_CONFIG)
    config["speeds"] = _sanitize_speeds(config.get("speeds", [50, 100]))
    return config
