"""System parameters with defaults and JSON load/save helpers."""

import json
import logging
import os

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "initial_funds": 300,
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "order_income": 100,
    "rider_speed": 100,
    "load_penalty": 200,
    "state_file": "dispatch_state.json",
}

_POSITIVE_KEYS = ("recruit_threshold", "recruit_cost", "rider_speed")
_NON_NEGATIVE_KEYS = ("order_income", "load_penalty")


class ConfigError(ValueError):
    """Raised when a configuration file contains invalid values."""


def validate_config(data):
    """Validate a configuration dictionary and merge it with defaults.

    Args:
        data: Mapping of configuration keys to values.

    Returns:
        A new dictionary containing every default key, overridden by valid
        values from ``data``.

    Raises:
        ConfigError: If a value has the wrong type or is out of range.
    """
    config = dict(DEFAULT_CONFIG)
    for key, value in data.items():
        if key not in DEFAULT_CONFIG:
            logger.warning("Ignoring unknown configuration key %r", key)
            continue
        if key == "state_file":
            if not isinstance(value, str) or not value:
                raise ConfigError("state_file must be a non-empty string")
            config[key] = value
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            raise ConfigError(f"{key} must be an integer")
        if key in _POSITIVE_KEYS and value <= 0:
            raise ConfigError(f"{key} must be greater than 0")
        if key in _NON_NEGATIVE_KEYS and value < 0:
            raise ConfigError(f"{key} must not be negative")
        config[key] = value
    return config


def load_config(path):
    """Load system parameters from a JSON file.

    If the file does not exist, the defaults are returned.

    Args:
        path: Path to a JSON file containing a configuration object.

    Returns:
        The validated configuration dictionary.

    Raises:
        ConfigError: If the file cannot be parsed or contains invalid values.
    """
    if not os.path.exists(path):
        logger.warning("Configuration file %s not found; using defaults", path)
        return dict(DEFAULT_CONFIG)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"cannot read {path}: {exc}") from None
    if not isinstance(data, dict):
        raise ConfigError("configuration root must be a JSON object")
    return validate_config(data)


def save_config(path, config):
    """Write a configuration dictionary to a JSON file.

    Args:
        path: Destination file path.
        config: Configuration dictionary to serialise.
    """
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2)
