"""JSON persistence for system settings and state snapshots."""

import json
import logging
import os
from typing import Any, Dict, Iterable

import config
import globalvar

logger = logging.getLogger("dispatch.persistence")

SETTING_KEYS = {
    "initial_funds": "INITIAL_FUNDS",
    "recruitment_cost": "RECRUITMENT_COST",
    "delivery_fee": "DELIVERY_FEE",
    "max_riders": "MAX_RIDERS",
    "max_orders_per_rider": "MAX_ORDERS_PER_RIDER",
    "base_speed": "BASE_SPEED",
    "speed_step": "SPEED_STEP",
    "load_penalty": "LOAD_PENALTY",
}


def load_settings(path: str) -> Dict[str, Any]:
    """Read a JSON settings file.

    Args:
        path: Settings file path.

    Returns:
        The parsed settings dictionary; empty when the file is missing or invalid.
    """
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read settings file %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        logger.warning("Settings file %s must contain a JSON object", path)
        return {}
    return data


def apply_settings(settings: Dict[str, Any]) -> None:
    """Override configuration constants with valid values from ``settings``.

    Invalid entries (non-integers or negatives) are ignored with a warning.

    Args:
        settings: Dictionary as returned by :func:`load_settings`.
    """
    for key, attr in SETTING_KEYS.items():
        if key not in settings:
            continue
        value = settings[key]
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            setattr(config, attr, value)
        else:
            logger.warning("Ignoring invalid setting %s=%r", key, value)


def save_state(path: str, system: Any, orders: Iterable[Any]) -> None:
    """Write a JSON snapshot of the system, riders, orders and settings.

    The file is written atomically via a temporary file.

    Args:
        path: Destination file path.
        system: A :class:`system.SystemManager` instance.
        orders: All orders to include in the order history.

    Raises:
        RuntimeError: If the file cannot be written.
    """
    data = {
        "tick": system.current_tick,
        "funds": system.funds,
        "rider_id_counter": int(globalvar.get_value("rider_id_counter", 0) or 0),
        "riders": [
            {
                "rider_id": r.rider_id,
                "x": r.x,
                "y": r.y,
                "speed": r.speed,
                "state": r.state,
                "special_case": r.special_case,
                "order_ids": [o.id for o in r.orders],
            }
            for r in system.riders
        ],
        "orders": [o.to_dict() for o in orders],
        "settings": {key: getattr(config, attr) for key, attr in SETTING_KEYS.items()},
    }
    temp_path = path + ".tmp"
    try:
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(temp_path, path)
    except OSError as exc:
        raise RuntimeError(f"could not save state to '{path}': {exc}") from exc
    logger.info("State saved to %s", path)
