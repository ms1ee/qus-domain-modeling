"""JSON persistence of system parameters, riders and order history."""

import json
import logging
import os

import config
import globalvar

logger = logging.getLogger(__name__)


def build_state(system, orders):
    """Assemble a JSON-serialisable snapshot of the whole system.

    Args:
        system: ``SystemManager`` instance.
        orders: ``OrderManager`` instance.

    Returns:
        dict: Snapshot containing config, funds, tick, riders, orders and
        rider event logs.
    """
    riders = system.list_riders()
    return {
        "config": dict(config.CONFIG),
        "tick": system.tick_count,
        "funds": system.funds,
        "riders": [rider.to_dict() for rider in riders],
        "rider_logs": {str(rider.rider_id): rider.log for rider in riders},
        "orders": [order.to_dict() for order in orders.all_orders()],
        "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
        "order_id_counter": globalvar.get_value("order_id_counter", 0),
    }


def save_state(path, system, orders):
    """Write the system snapshot to ``path`` atomically.

    Args:
        path: Destination JSON file.
        system: ``SystemManager`` instance.
        orders: ``OrderManager`` instance.

    Returns:
        str: The path that was written.

    Raises:
        OSError: If the file cannot be written.
    """
    data = build_state(system, orders)
    temp_path = path + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    os.replace(temp_path, path)
    logger.info("State saved to %s", path)
    return path
