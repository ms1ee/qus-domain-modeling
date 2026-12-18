"""System configuration defaults, JSON loading and JSON snapshot saving."""

import copy
import json
import logging
import os

logger = logging.getLogger("dispatch.config")

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "recruitment_cost": 200,
    "max_riders": 12,
    "min_speed": 20,
    "max_speed": 40,
    "rider_load_penalty": 150,
    "snapshot_file": "dispatch_snapshot.json",
}


def load_config(path=None):
    """Load system parameters from a JSON file, falling back to defaults.

    Unknown keys are ignored. Invalid values are replaced by defaults and a
    message is logged, so the system always starts in a consistent state.

    Args:
        path: Optional path to a JSON configuration file.

    Returns:
        A dictionary of configuration values.
    """
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    if not path:
        return cfg
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read configuration '%s': %s", path, exc)
        return cfg
    if not isinstance(data, dict):
        logger.error("Configuration '%s' must contain a JSON object", path)
        return cfg
    for key, value in data.items():
        if key not in DEFAULT_CONFIG:
            logger.warning("Ignoring unknown configuration key '%s'", key)
            continue
        try:
            cfg[key] = type(DEFAULT_CONFIG[key])(value)
        except (TypeError, ValueError):
            logger.error("Invalid value for '%s': %r; using default", key, value)
    if cfg["min_speed"] < 1 or cfg["min_speed"] > cfg["max_speed"]:
        logger.error("Invalid speed range; using default speed range")
        cfg["min_speed"] = DEFAULT_CONFIG["min_speed"]
        cfg["max_speed"] = DEFAULT_CONFIG["max_speed"]
    if cfg["max_riders"] < 1:
        logger.error("max_riders must be at least 1; using default")
        cfg["max_riders"] = DEFAULT_CONFIG["max_riders"]
    return cfg


def save_snapshot(path, system, orders, riders):
    """Write system parameters, riders and order history to a JSON file.

    The file is written to a temporary name first and then moved into place
    so that a failure never leaves a truncated snapshot behind.

    Args:
        path: Destination file path.
        system: The SystemManager instance.
        orders: Iterable of Order objects (order history).
        riders: Iterable of Rider objects.

    Raises:
        OSError: If the file cannot be written.
    """
    data = {
        "system": {
            "funds": system.funds,
            "rider_id_counter": system.rider_id_counter,
            "running_state": system.running_state,
            "simulated_time": system.simulated_time,
        },
        "config": dict(system.config),
        "riders": [
            {
                "rider_id": rider.rider_id,
                "x": rider.x,
                "y": rider.y,
                "speed": rider.speed,
                "state": rider.state,
                "special_case": rider.special_case,
                "order_ids": [order.id for order in rider.orders],
                "completed_count": rider.completed_count,
                "distance_traveled": rider.distance_traveled,
            }
            for rider in riders
        ],
        "orders": [order.to_dict() for order in orders],
    }
    temp_path = path + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    os.replace(temp_path, path)
    logger.info("Snapshot saved to %s", path)
