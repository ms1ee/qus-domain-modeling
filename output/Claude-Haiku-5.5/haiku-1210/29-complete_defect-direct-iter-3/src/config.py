"""Constants and configuration handling for the dispatch simulator.

Map geometry is fixed: an 800x800 coordinate space split into an 8x8 grid
of 100x100 cells. Operational parameters can be overridden through a JSON
configuration file.
"""

import json
import logging
import os

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8

DEFAULT_CONFIG = {
    "initial_funds": 300,
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "max_riders": 50,
    "rider_speed": 20,
    "start_x": 400,
    "start_y": 400,
    "max_orders_per_rider": 3,
    "load_penalty": 200,
    "order_fee": 150,
    "fuel_units_per_cost": 10,
    "turn_penalty": 10,
    "state_file": "dispatch_state.json",
}

_POSITIVE_KEYS = {
    "rider_speed",
    "max_riders",
    "max_orders_per_rider",
    "fuel_units_per_cost",
}


def load_config(path=None):
    """Load system parameters from a JSON file, falling back to defaults.

    The file may either be a flat JSON object of parameter names or an
    object with a ``"parameters"`` key holding those names. Unknown keys,
    wrongly typed values and non-positive values for positive-only keys
    are ignored with a warning.

    Args:
        path: Path to the JSON configuration file, or ``None``.

    Returns:
        A new dictionary containing all configuration parameters.
    """
    config = dict(DEFAULT_CONFIG)
    if not path:
        return config
    if not os.path.exists(path):
        logger.info("Config file %s not found; using defaults.", path)
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        logger.warning("Could not read config %s (%s); using defaults.",
                       path, exc)
        return config

    params = data.get("parameters", data) if isinstance(data, dict) else None
    if not isinstance(params, dict):
        logger.warning("Config %s has an invalid layout; using defaults.",
                       path)
        return config

    for key, value in params.items():
        default = DEFAULT_CONFIG.get(key)
        if default is None:
            logger.warning("Unknown config key %r ignored.", key)
            continue
        if type(value) is not type(default):
            logger.warning("Config key %r has the wrong type; ignored.", key)
            continue
        if key in _POSITIVE_KEYS and value <= 0:
            logger.warning("Config key %r must be positive; ignored.", key)
            continue
        config[key] = value
    return config


def write_json(path, data):
    """Write a dictionary to a JSON file with indentation.

    Args:
        path: Destination file path.
        data: JSON-serialisable dictionary.

    Raises:
        OSError: If the file cannot be written.
    """
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
