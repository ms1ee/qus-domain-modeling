"""Configuration loading and JSON state persistence.

Configuration is read from an optional JSON file. Unknown keys are ignored,
and invalid numeric values fall back to the defaults.
"""

import json
import logging
import os

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "starting_funds": 300,
    "hire_threshold": 300,
    "hire_cost": 300,
    "max_riders": 50,
    "rider_speed": 100,
    "delivery_fee": 100,
    "allow_street_priority": True,
}

_POSITIVE_INT_KEYS = ("hire_threshold", "hire_cost", "max_riders", "rider_speed")
_INT_KEYS = ("starting_funds", "delivery_fee")


def load_config(path=None) -> dict:
    """Load configuration from a JSON file, merged over the defaults.

    Args:
        path: Path to a JSON configuration file, or None for defaults only.

    Returns:
        A new configuration dictionary.
    """
    cfg = dict(DEFAULT_CONFIG)
    if path is None:
        return cfg
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        logger.warning("Config file %s not found; using defaults.", path)
        return cfg
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Cannot read config file %s: %s; using defaults.", path, exc)
        return cfg

    if not isinstance(data, dict):
        logger.error("Config file %s must contain a JSON object.", path)
        return cfg

    for key in DEFAULT_CONFIG:
        if key not in data:
            continue
        value = data[key]
        if key in _POSITIVE_INT_KEYS:
            if isinstance(value, int) and not isinstance(value, bool) and value > 0:
                cfg[key] = value
            else:
                logger.warning("Invalid value for %s; using default.", key)
        elif key in _INT_KEYS:
            if isinstance(value, int) and not isinstance(value, bool):
                cfg[key] = value
            else:
                logger.warning("Invalid value for %s; using default.", key)
        else:
            cfg[key] = bool(value)
    return cfg


def save_state(path, system) -> None:
    """Persist the system snapshot (parameters, riders, orders) as JSON.

    The file is written to a temporary path first and then atomically
    replaced to avoid corrupting an existing file.

    Args:
        path: Destination JSON file path.
        system: A ``SystemManager`` instance.
    """
    riders = []
    for rider in system.riders:
        riders.append({
            "rider_id": rider.rider_id,
            "x": rider.x,
            "y": rider.y,
            "speed": rider.speed,
            "state": rider.state,
            "special_case": rider.special_case,
            "orders": [order.id for order in rider.orders],
            "completed_count": rider.completed_count,
        })
    state = {
        "config": system.config,
        "funds": system.funds,
        "current_tick": system.current_tick,
        "rider_id_counter": system.rider_id_counter,
        "riders": riders,
        "orders": [order.to_dict() for order in system.order_manager.orders],
    }
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(state, handle, indent=2)
    os.replace(tmp_path, path)
    logger.info("System state saved to %s", path)
