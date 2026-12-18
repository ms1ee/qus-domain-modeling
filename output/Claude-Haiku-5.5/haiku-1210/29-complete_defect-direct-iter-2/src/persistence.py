"""JSON persistence for system parameters, riders, and order history."""

import json
import logging
import os
import tempfile

import config
import globalvar
from order_model import Order, reset_order_counter
from rider import Rider
from system import SystemManager

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 1


def save_state(path, manager):
    """Write the full simulation state to a JSON file atomically.

    Args:
        path: Destination file path.
        manager: The active SystemManager (kept for interface symmetry).

    Raises:
        OSError: If the file cannot be written.
    """
    orders = globalvar.get_value("orders", [])
    history = globalvar.get_value("order_history", [])
    data = {
        "version": SCHEMA_VERSION,
        "tick": manager.current_tick,
        "funds": manager.funds,
        "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
        "riders": [r.to_dict() for r in manager.riders],
        "orders": [o.to_dict() for o in orders],
        "order_history": [o.id for o in history],
    }
    directory = os.path.dirname(os.path.abspath(path))
    fd, tmp_path = tempfile.mkstemp(dir=directory, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(tmp_path, path)
    except Exception:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise
    logger.info("Saved state to %s", path)


def load_state(path):
    """Restore the simulation state from a JSON file.

    Args:
        path: Source file path.

    Returns:
        A SystemManager bound to the restored global state.

    Raises:
        ValueError: If the file has an unsupported schema version.
        OSError / json.JSONDecodeError: If the file cannot be read or parsed.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if data.get("version") != SCHEMA_VERSION:
        raise ValueError(f"Unsupported state file version: {data.get('version')}")

    orders_by_id = {}
    orders = []
    for order_data in data.get("orders", []):
        order = Order.from_dict(order_data)
        orders.append(order)
        orders_by_id[order.id] = order
    history = [orders_by_id[i] for i in data.get("order_history", []) if i in orders_by_id]
    riders = [Rider.from_dict(rd, orders_by_id) for rd in data.get("riders", [])]
    reset_order_counter(max(orders_by_id, default=0) + 1)

    globalvar._init()
    globalvar.set_value("tick", int(data.get("tick", 0)))
    globalvar.set_value("funds", int(data.get("funds", 0)))
    globalvar.set_value("rider_id_counter", int(data.get("rider_id_counter", 0)))
    globalvar.set_value("riders", riders)
    globalvar.set_value("orders", orders)
    globalvar.set_value("order_history", history)
    logger.info("Loaded state from %s", path)
    return SystemManager()


def load_config(path):
    """Override configuration constants from a JSON file if it exists.

    Only upper-case keys that already exist in ``config`` are applied.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        List of key names that were overridden.
    """
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Ignoring unreadable config %s: %s", path, exc)
        return []
    applied = []
    for key, value in data.items():
        if key.isupper() and hasattr(config, key):
            setattr(config, key, value)
            applied.append(key)
    logger.info("Applied configuration overrides: %s", applied)
    return applied
