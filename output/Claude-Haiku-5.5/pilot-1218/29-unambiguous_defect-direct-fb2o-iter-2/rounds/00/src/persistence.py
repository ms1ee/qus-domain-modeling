"""JSON persistence of system parameters, riders and order history."""

import json
import logging
import os
from typing import Any, Dict

try:
    from . import globalvar
    from .config import (
        MAP_SIZE,
        CELL_SIZE,
        INITIAL_FUNDS,
        RIDER_RECRUIT_COST,
        MAX_RIDERS,
        MAX_ORDERS_PER_RIDER,
        DEFAULT_SAVE_FILE,
    )
    from .order_model import Order
    from .rider import Rider
except ImportError:  # pragma: no cover - executed when run as top-level module
    import globalvar
    from config import (
        MAP_SIZE,
        CELL_SIZE,
        INITIAL_FUNDS,
        RIDER_RECRUIT_COST,
        MAX_RIDERS,
        MAX_ORDERS_PER_RIDER,
        DEFAULT_SAVE_FILE,
    )
    from order_model import Order
    from rider import Rider

logger = logging.getLogger(__name__)


def build_state() -> Dict[str, Any]:
    """Collect the current system state into a JSON-compatible dictionary."""
    riders = globalvar.get_value("riders") or []
    orders = globalvar.get_value("orders") or []
    return {
        "version": 1,
        "config": {
            "map_size": MAP_SIZE,
            "cell_size": CELL_SIZE,
            "initial_funds": INITIAL_FUNDS,
            "recruit_cost": RIDER_RECRUIT_COST,
            "max_riders": MAX_RIDERS,
            "max_orders_per_rider": MAX_ORDERS_PER_RIDER,
        },
        "system": {
            "funds": int(globalvar.get_value("funds", 0)),
            "tick": int(globalvar.get_value("tick", 0)),
            "rider_id_counter": int(globalvar.get_value("rider_id_counter", 0)),
        },
        "riders": [r.to_dict() for r in riders],
        "orders": [o.to_dict() for o in orders],
    }


def save_state(path: str = DEFAULT_SAVE_FILE) -> str:
    """Write the system state to a JSON file atomically.

    Args:
        path: Destination file path.

    Returns:
        The path written to.

    Raises:
        OSError: If the file cannot be written.
    """
    data = build_state()
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    os.replace(tmp_path, path)
    logger.info("State saved to %s", path)
    return path


def load_state(path: str = DEFAULT_SAVE_FILE) -> Dict[str, int]:
    """Restore the system state from a JSON file.

    Args:
        path: Source file path.

    Returns:
        A summary dictionary with counts of restored riders and orders.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the file content is not valid state data.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in {path}: {exc}") from None

    try:
        orders = [Order.from_dict(item) for item in data.get("orders", [])]
        lookup = {order.id: order for order in orders}
        riders = [Rider.from_dict(item, lookup) for item in data.get("riders", [])]
        system_data = data.get("system", {})
        globalvar.set_value("orders", orders)
        globalvar.set_value("riders", riders)
        globalvar.set_value("funds", int(system_data.get("funds", INITIAL_FUNDS)))
        globalvar.set_value("tick", int(system_data.get("tick", 0)))
        globalvar.set_value("rider_id_counter", int(system_data.get("rider_id_counter", len(riders))))
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"malformed state file {path}: {exc}") from None

    logger.info("State loaded from %s", path)
    return {"riders": len(riders), "orders": len(orders)}
