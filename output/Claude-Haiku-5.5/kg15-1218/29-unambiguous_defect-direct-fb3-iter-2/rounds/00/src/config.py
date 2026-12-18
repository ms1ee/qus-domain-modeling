"""System parameters with optional JSON overrides.

The active parameters live in ``CONFIG``. Call :func:`load_config` to merge
values from a JSON file; unknown keys are ignored with a warning.
"""

import copy
import json
import logging

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "initial_funds": 10000,
    "recruit_cost": 500,
    "delivery_fee": 30,
    "max_riders": 20,
    "max_orders_per_rider": 3,
    "load_penalty": 200,
    "rider_speeds": [40, 50, 60],
}

CONFIG = copy.deepcopy(DEFAULT_CONFIG)


def reset_config():
    """Restore every parameter to its default value."""
    CONFIG.clear()
    CONFIG.update(copy.deepcopy(DEFAULT_CONFIG))


def _validate(key, value):
    """Validate a single configuration value.

    Args:
        key: Parameter name.
        value: Candidate value from the JSON file.

    Raises:
        RuntimeError: If the value has an invalid type or range.
    """
    if key == "rider_speeds":
        if (not isinstance(value, list) or not value
                or any(not isinstance(v, int) or isinstance(v, bool) or v <= 0
                       for v in value)):
            raise RuntimeError("'rider_speeds' must be a non-empty list of positive integers")
        return list(value)
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise RuntimeError(f"'{key}' must be a non-negative integer")
    return value


def load_config(path):
    """Load parameter overrides from a JSON file.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        The updated ``CONFIG`` dictionary.

    Raises:
        RuntimeError: If the file cannot be read, is not a JSON object, or
            contains invalid values.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"cannot load config '{path}': {exc}") from exc
    if not isinstance(data, dict):
        raise RuntimeError("configuration root must be a JSON object")
    for key, value in data.items():
        if key not in DEFAULT_CONFIG:
            logger.warning("Ignoring unknown config key '%s'", key)
            continue
        CONFIG[key] = _validate(key, value)
    logger.info("Configuration loaded from %s", path)
    return CONFIG
