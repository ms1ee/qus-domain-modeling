"""Configuration parameters for the food delivery dispatch simulator.

The defaults below describe the 800x800 map (8x8 cells of 100 units), the
rider parameters, the recruitment rules and the ASCII map layout. A JSON
configuration file can override any of these values at start-up.
"""

import json
import logging
import os

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "recruit_cost": 500,
    "recruit_min_funds": 300,
    "map_size": 800,
    "cell_size": 100,
    "input_min": 0,
    "input_max": 1000,
    # Initial rider attributes (PRD 2.1): speed 10 units/tick.
    "rider_speed": 10,
    # Initial rider location (PRD 2.1, product owner clarification).
    "rider_start_x": 435,
    "rider_start_y": 385,
    "map_char_step": 50,
    "map_chars": 16,
}

# Keys that must be strictly positive integers when overridden.
POSITIVE_KEYS = {
    "recruit_cost",
    "map_size",
    "cell_size",
    "rider_speed",
    "map_char_step",
    "map_chars",
}

CONFIG = dict(DEFAULT_CONFIG)


def load_config(path):
    """Load parameter overrides from a JSON configuration file.

    Unknown keys are ignored with a warning. Values must be integers, and
    keys listed in ``POSITIVE_KEYS`` must be greater than zero.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        True if the file was found and loaded, False if it does not exist.

    Raises:
        ValueError: If the file content is malformed or contains invalid values.
        OSError: If the file cannot be read.
    """
    if not os.path.exists(path):
        logger.info("No configuration file at %s; using defaults.", path)
        return False

    with open(path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON in configuration file: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")

    for key, value in data.items():
        if key not in DEFAULT_CONFIG:
            logger.warning("Ignoring unknown configuration key: %s", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"configuration key '{key}' must be an integer")
        if key in POSITIVE_KEYS and value <= 0:
            raise ValueError(f"configuration key '{key}' must be positive")
        CONFIG[key] = value

    if CONFIG["map_size"] % CONFIG["cell_size"] != 0:
        raise ValueError("map_size must be a multiple of cell_size")

    logger.info("Configuration loaded from %s", path)
    return True
