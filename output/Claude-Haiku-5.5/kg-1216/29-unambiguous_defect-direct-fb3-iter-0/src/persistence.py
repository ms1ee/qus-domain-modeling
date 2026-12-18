"""JSON persistence for system parameters, riders and order history."""

import json
import logging

import globalvar
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)

FORMAT_VERSION = 1


def save_state(path):
    """Write the current simulation state to a JSON file.

    Args:
        path: Destination file path.

    Returns:
        The path that was written.
    """
    orders = globalvar.get_value("orders", []) or []
    riders = globalvar.get_value("riders", []) or []
    data = {
        "version": FORMAT_VERSION,
        "funds": globalvar.get_value("funds", 0),
        "tick": globalvar.get_value("tick", 0),
        "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
        "order_counter": globalvar.get_value("order_counter", 0),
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
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    logger.info("State saved to %s", path)
    return path


def load_state(path):
    """Restore the simulation state from a JSON file.

    The global store is reset first, then funds, counters, orders and riders
    are restored, and every rider's route is rebuilt.

    Args:
        path: Source file path.

    Raises:
        OSError, json.JSONDecodeError, KeyError, ValueError: On unreadable or
            malformed files. The global store is left in the reset state.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    globalvar._init()
    globalvar.set_value("funds", int(data["funds"]))
    globalvar.set_value("tick", int(data["tick"]))
    globalvar.set_value("rider_id_counter", int(data["rider_id_counter"]))

    orders_by_id = {}
    for order_data in data.get("orders", []):
        order = Order.from_dict(order_data)
        orders_by_id[order.id] = order
    globalvar.set_value("orders", list(orders_by_id.values()))
    globalvar.set_value("order_counter", max([int(data.get("order_counter", 0))]
                                             + list(orders_by_id.keys())))

    restored = []
    for rider_data in data.get("riders", []):
        rider = Rider(rider_data["rider_id"])
        rider.x = int(rider_data["x"])
        rider.y = int(rider_data["y"])
        rider.speed = int(rider_data["speed"])
        rider.state = int(rider_data["state"])
        rider.special_case = bool(rider_data.get("special_case", False))
        rider.orders = [orders_by_id[i] for i in rider_data.get("order_ids", [])
                        if i in orders_by_id]
        # Orders restored from a save were already accepted; do not log them again.
        rider._announced = list(rider.orders)
        rider.log = list(rider_data.get("log", []))
        restored.append(rider)
    globalvar.set_value("riders", restored)
    for rider in restored:
        rider.rebuild_route()
    logger.info("State loaded from %s", path)
