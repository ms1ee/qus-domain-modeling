"""JSON persistence for configuration, rider information and order history."""

import copy
import json
import logging
import os

import config
import globalvar

logger = logging.getLogger(__name__)

PARAM_TYPES = {
    "initial_funds": int,
    "recruit_cost": int,
    "max_riders": int,
    "order_fee": int,
    "rider_upkeep": int,
    "load_penalty": int,
    "rider_speeds": list,
}


def load_config(path):
    """Load system parameters from a JSON file and apply them.

    The file may contain the parameters at top level or under a "params"
    key. Missing or invalid entries fall back to the defaults, so a broken
    configuration never prevents startup.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        The effective parameter dictionary.
    """
    params = copy.deepcopy(config.DEFAULT_PARAMS)
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Could not read configuration %s: %s", path, exc)
            data = {}
        section = data.get("params", data) if isinstance(data, dict) else {}
        for key, expected in PARAM_TYPES.items():
            if key not in section:
                continue
            value = section[key]
            if expected is int:
                valid = isinstance(value, int) and not isinstance(value, bool) and value >= 0
            else:
                valid = (isinstance(value, list) and bool(value)
                         and all(isinstance(v, int) and v > 0 for v in value))
            if valid:
                params[key] = value
            else:
                logger.warning("Ignoring invalid configuration value for %s", key)
    globalvar.set_value("params", params)
    globalvar.set_value("funds", params["initial_funds"])
    logger.info("Configuration loaded from %s", path)
    return params


def save_state(path, system, orders):
    """Write the parameters, riders and order history to a JSON file.

    The file is written to a temporary name and then moved into place so
    that a failure never leaves a truncated state file behind.

    Args:
        path: Destination file path.
        system: The SystemManager instance.
        orders: Iterable of Order objects to record.

    Raises:
        OSError: If the file cannot be written.
    """
    data = {
        "tick": system.current_tick,
        "funds": system.funds,
        "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
        "params": globalvar.get_value("params"),
        "riders": [rider.to_dict() for rider in system.riders],
        "orders": [order.to_dict() for order in orders],
    }
    tmp_path = path + ".tmp"
    try:
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(tmp_path, path)
    except OSError as exc:
        logger.error("Failed to save state to %s: %s", path, exc)
        raise
    logger.info("State saved to %s", path)
