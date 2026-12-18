"""JSON persistence for configuration parameters, riders and order history."""

import json
import logging
from typing import Any, Dict

import globalvar

LOGGER = logging.getLogger(__name__)

CONFIG_KEYS = ("funds", "rider_speed", "recruit_cost", "recruit_threshold")


def load_config(path: str) -> bool:
    """Load overridable system parameters from a JSON file.

    The file may either be a flat object or contain a ``"parameters"``
    object. Only keys in :data:`CONFIG_KEYS` with integer values are applied.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        True if a file was read successfully, False otherwise.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        LOGGER.info("No configuration file at %s; using defaults", path)
        return False
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.warning("Could not read configuration %s: %s", path, exc)
        return False

    if not isinstance(data, dict):
        LOGGER.warning("Configuration %s is not a JSON object", path)
        return False
    params = data.get("parameters", data)
    if not isinstance(params, dict):
        return False
    for key in CONFIG_KEYS:
        value = params.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            globalvar.set_value(key, value)
    return True


def build_state() -> Dict[str, Any]:
    """Return a JSON-serialisable snapshot of the system state."""
    riders = globalvar.get_value("riders", []) or []
    orders = globalvar.get_value("orders", []) or []
    return {
        "parameters": {key: globalvar.get_value(key) for key in CONFIG_KEYS},
        "simulated_time": globalvar.get_value("simulated_time", 0),
        "riders": [
            {
                "rider_id": r.rider_id,
                "x": r.x,
                "y": r.y,
                "speed": r.speed,
                "state": r.state,
                "special_case": r.special_case,
                "order_ids": [o.id for o in r.orders],
                "log": r.log,
            }
            for r in riders
        ],
        "orders": [o.to_dict() for o in orders],
    }


def save_state(path: str) -> None:
    """Write the current system state to a JSON file.

    Args:
        path: Destination file path.

    Raises:
        OSError: If the file cannot be written.
    """
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(build_state(), handle, indent=2)
    LOGGER.info("State saved to %s", path)
