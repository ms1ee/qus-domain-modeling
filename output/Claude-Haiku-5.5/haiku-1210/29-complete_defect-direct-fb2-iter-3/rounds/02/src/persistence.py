"""JSON persistence: state snapshots and configuration overrides."""

import json
import logging

import config
import globalvar

logger = logging.getLogger(__name__)

CONFIG_KEYS = {
    "initial_funds": "INITIAL_FUNDS",
    "recruit_threshold": "RECRUIT_THRESHOLD",
    "hire_cost": "HIRE_COST",
    "order_fee": "ORDER_FEE",
    "default_speed": "DEFAULT_SPEED",
    "load_penalty": "LOAD_PENALTY",
    "max_blocked_ticks": "MAX_BLOCKED_TICKS",
}


def apply_config(path: str) -> dict:
    """Load a JSON configuration file and override system parameters.

    Only keys listed in ``CONFIG_KEYS`` are applied; unknown keys are
    ignored. Values must be non-negative integers.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        The parsed configuration dictionary.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or a value is invalid.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("configuration root must be a JSON object")
    for key, attribute in CONFIG_KEYS.items():
        if key not in data:
            continue
        value = data[key]
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"config '{key}' must be a non-negative integer")
        setattr(config, attribute, value)
        logger.info("config %s = %s", attribute, value)
    return data


def save_snapshot(path: str) -> None:
    """Write the current system state to a JSON file.

    Args:
        path: Destination file path.

    Raises:
        OSError: If the file cannot be written.
    """
    data = {
        "tick": globalvar.get_value("tick", 0),
        "funds": globalvar.get_value("funds", 0),
        "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
        "order_counter": globalvar.get_value("order_counter", 0),
        "riders": [r.to_dict() for r in globalvar.get_value("riders", [])],
        "orders": [o.to_dict() for o in globalvar.get_value("orders", [])],
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    logger.info("snapshot written to %s", path)
