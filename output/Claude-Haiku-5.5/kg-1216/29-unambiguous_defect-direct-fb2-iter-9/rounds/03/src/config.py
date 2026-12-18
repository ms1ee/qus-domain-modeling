"""System-wide constants and tunable parameters.

Map geometry is fixed by the PRD. Tunable parameters can be overridden by a
JSON configuration file loaded with :func:`load_config`.
"""

import json
import logging
import os

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8
NODES_PER_SIDE = GRID_SIZE + 1

DEFAULTS = {
    "initial_funds": 1000,
    "recruit_cost": 200,
    "max_riders": 20,
    "delivery_fee": 30,
    "rider_speed": 10,
    "load_penalty": 150,
    "turn_penalty": 0.5,
    "congestion_penalty": 0.25,
    "max_ticks_per_order": 5000,
}

CONFIG = dict(DEFAULTS)


def load_config(path):
    """Load parameter overrides from a JSON file.

    Unknown keys and invalid values are ignored with a warning. A missing
    file is not an error; defaults remain in effect.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        dict: The effective configuration dictionary.
    """
    if not os.path.exists(path):
        logger.info("No configuration file at %s; using defaults.", path)
        return CONFIG
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        logger.warning("Could not read configuration %s: %s", path, exc)
        return CONFIG
    if not isinstance(data, dict):
        logger.warning("Configuration %s must contain a JSON object.", path)
        return CONFIG
    for key, value in data.items():
        if key not in DEFAULTS:
            logger.warning("Ignoring unknown configuration key '%s'.", key)
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            logger.warning("Ignoring non-numeric value for '%s'.", key)
            continue
        CONFIG[key] = value
    return CONFIG


def get(key):
    """Return the effective value of a configuration parameter.

    Args:
        key: Parameter name.

    Returns:
        The configured value.
    """
    return CONFIG[key]
