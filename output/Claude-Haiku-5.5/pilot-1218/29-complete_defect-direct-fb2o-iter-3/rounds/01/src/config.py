"""Configurable simulation parameters and optional JSON configuration loader.

Parameters can be overridden by a JSON file (``config.json`` in the project
root by default). The file may either be a flat object of parameter names or
an object with a ``"parameters"`` key containing those names.
"""

import json
import logging
import os

logger = logging.getLogger("dispatch.config")

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_CONFIG_PATH = os.path.join(PROJECT_ROOT, "config.json")
DEFAULT_STATE_PATH = os.path.join(PROJECT_ROOT, "dispatch_state.json")

PARAMS = {
    "initial_funds": 300,          # funds at system start
    "recruit_threshold": 300,      # funds needed to recruit a rider
    "hire_cost": 300,              # funds deducted when a rider is hired
    "max_riders": 20,              # upper bound on the rider pool
    "rider_speed": 1,              # units per tick
    "delivery_fee": 150,           # revenue per completed delivery
    "distance_cost_divisor": 20,   # operating cost = distance // divisor
    "max_orders_per_rider": 3,     # simultaneous orders a rider may hold
    "load_penalty": 150,           # assignment score penalty per held order
    "max_wait_ticks": 3,           # ticks a rider waits before forcing a move
    "log_file": os.path.join(PROJECT_ROOT, "dispatch.log"),
}


def load_config(path=DEFAULT_CONFIG_PATH):
    """Load parameter overrides from a JSON file.

    Unknown keys and values with an incompatible type are ignored with a
    warning. Missing files are not an error.

    Args:
        path: Location of the JSON configuration file.

    Returns:
        True if the file was read successfully, otherwise False.
    """
    if not os.path.isfile(path):
        logger.info("No configuration file at %s; using defaults.", path)
        return False
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read configuration %s: %s", path, exc)
        return False
    if not isinstance(data, dict):
        logger.warning("Configuration %s must contain a JSON object.", path)
        return False

    params = data.get("parameters", data)
    if not isinstance(params, dict):
        logger.warning("'parameters' in %s must be a JSON object.", path)
        return False

    for key, value in params.items():
        if key not in PARAMS:
            logger.warning("Ignoring unknown configuration key '%s'.", key)
            continue
        default = PARAMS[key]
        if isinstance(default, bool) or isinstance(value, bool):
            logger.warning("Ignoring boolean value for '%s'.", key)
            continue
        if isinstance(default, int) and isinstance(value, int) and value >= 0:
            PARAMS[key] = value
        elif isinstance(default, str) and isinstance(value, str):
            PARAMS[key] = value
        else:
            logger.warning("Ignoring invalid value %r for '%s'.", value, key)
    logger.info("Configuration loaded from %s.", path)
    return True
