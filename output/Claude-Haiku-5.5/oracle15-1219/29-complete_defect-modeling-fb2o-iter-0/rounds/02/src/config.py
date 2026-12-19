"""Configuration parameters for the food delivery dispatch simulator.

Defaults live in :data:`DEFAULT_CONFIG`. An optional JSON file can override
any of these keys through :func:`load_config`. Invalid values fall back to
their defaults and a warning is logged.
"""

import copy
import json
import logging

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = "config.json"

DEFAULT_CONFIG = {
    "map_size": 800,
    "cell_size": 100,
    "grid_size": 8,
    "initial_funds": 300,
    "recruit_threshold": 300,
    "rider_cost": 300,
    "max_riders": 20,
    "delivery_fee": 100,
    "fuel_divisor": 20,
    "rider_speed": 100,
    "max_orders_per_rider": 3,
    "load_penalty": 200,
    "max_ticks_per_order": 10000,
    "depot": [450, 450],
    "state_file": "state.json",
}

CONFIG = copy.deepcopy(DEFAULT_CONFIG)

_POSITIVE_KEYS = (
    "map_size",
    "cell_size",
    "grid_size",
    "rider_speed",
    "max_orders_per_rider",
    "max_ticks_per_order",
    "max_riders",
    "fuel_divisor",
)
_NON_NEGATIVE_KEYS = ("rider_cost", "recruit_threshold", "delivery_fee",
                      "load_penalty")


def _is_int(value):
    """Return True when ``value`` is an int (bool is rejected)."""
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_config():
    """Replace invalid entries with their default values."""
    for key in _POSITIVE_KEYS:
        if not _is_int(CONFIG[key]) or CONFIG[key] <= 0:
            logger.warning("Invalid value for %s; using default.", key)
            CONFIG[key] = copy.deepcopy(DEFAULT_CONFIG[key])
    for key in _NON_NEGATIVE_KEYS:
        if not _is_int(CONFIG[key]) or CONFIG[key] < 0:
            logger.warning("Invalid value for %s; using default.", key)
            CONFIG[key] = copy.deepcopy(DEFAULT_CONFIG[key])
    if not _is_int(CONFIG["initial_funds"]):
        logger.warning("Invalid initial_funds; using default.")
        CONFIG["initial_funds"] = DEFAULT_CONFIG["initial_funds"]
    depot = CONFIG["depot"]
    if (not isinstance(depot, list) or len(depot) != 2
            or not all(_is_int(v) for v in depot)):
        logger.warning("Invalid depot; using default.")
        CONFIG["depot"] = copy.deepcopy(DEFAULT_CONFIG["depot"])
    expected_map = CONFIG["grid_size"] * CONFIG["cell_size"]
    if CONFIG["map_size"] != expected_map:
        logger.warning("map_size must equal grid_size * cell_size; "
                       "using %s.", expected_map)
        CONFIG["map_size"] = expected_map


def load_config(path=DEFAULT_CONFIG_PATH):
    """Load system parameters from a JSON file.

    Unknown keys are ignored with a warning. Missing files keep the
    defaults. The module-level :data:`CONFIG` dictionary is updated in place.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        The active configuration dictionary.
    """
    CONFIG.clear()
    CONFIG.update(copy.deepcopy(DEFAULT_CONFIG))
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        logger.info("Config file %s not found; using defaults.", path)
        return CONFIG
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s (%s); using defaults.",
                       path, exc)
        return CONFIG
    if not isinstance(data, dict):
        logger.warning("Config %s must contain a JSON object.", path)
        return CONFIG
    for key, value in data.items():
        if key in DEFAULT_CONFIG:
            CONFIG[key] = value
        else:
            logger.warning("Unknown config key ignored: %s", key)
    _validate_config()
    return CONFIG
