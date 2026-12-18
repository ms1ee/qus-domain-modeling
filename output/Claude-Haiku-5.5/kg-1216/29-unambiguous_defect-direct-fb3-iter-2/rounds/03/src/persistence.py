"""Save and load the simulation state as a JSON configuration file."""

import json
import logging
import os

import config
import globalvar
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)


def save_state(path=config.DEFAULT_STATE_FILE):
    """Write system parameters, riders and order history to a JSON file.

    Args:
        path: Destination file path.

    Returns:
        The path that was written.
    """
    riders = globalvar.get_value("riders", [])
    orders = globalvar.get_value("orders", [])
    data = {
        "version": 1,
        "config": {
            "map_size": config.MAP_SIZE,
            "cell_size": config.CELL_SIZE,
            "initial_funds": config.INITIAL_FUNDS,
            "recruit_cost": config.RECRUIT_COST,
            "max_riders": config.MAX_RIDERS,
            "rider_speed": config.RIDER_SPEED,
            "rider_capacity": config.RIDER_CAPACITY,
            "load_penalty": config.LOAD_PENALTY,
            "delivery_fee": config.DELIVERY_FEE,
        },
        "funds": globalvar.get_value("funds", 0),
        "time": globalvar.get_value("time", 0),
        "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
        "order_id_counter": globalvar.get_value("order_id_counter", 0),
        "riders": [
            {
                "rider_id": r.rider_id,
                "x": r.x,
                "y": r.y,
                "speed": r.speed,
                "state": r.state,
                "special_case": r.special_case,
                "distance_travelled": r.distance_travelled,
                "orders": [o.id for o in r.orders],
            }
            for r in riders
        ],
        "orders": [o.to_dict() for o in orders],
        "order_history": list(globalvar.get_value("order_history", [])),
    }
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    os.replace(tmp_path, path)
    logger.info("State saved to %s", path)
    return path


def load_state(path=config.DEFAULT_STATE_FILE):
    """Restore the simulation state from a JSON file.

    Args:
        path: Source file path.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the file content is malformed.
    """
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in {path}: {exc}") from None

    try:
        orders_by_id = {}
        for od in data.get("orders", []):
            order = Order.from_dict(od)
            orders_by_id[order.id] = order

        riders = []
        for rd in data.get("riders", []):
            rider = Rider(int(rd["rider_id"]))
            rider.log = []
            rider.x = int(rd["x"])
            rider.y = int(rd["y"])
            rider.speed = int(rd.get("speed", config.RIDER_SPEED))
            rider.state = int(rd.get("state", Rider.IDLE))
            rider.special_case = bool(rd.get("special_case", False))
            rider.distance_travelled = int(rd.get("distance_travelled", 0))
            rider.orders = [orders_by_id[i] for i in rd.get("orders", [])
                            if i in orders_by_id]
            riders.append(rider)

        globalvar._init()
        globalvar.set_value("funds", int(data["funds"]))
        globalvar.set_value("time", int(data.get("time", 0)))
        globalvar.set_value("rider_id_counter",
                            int(data.get("rider_id_counter", 0)))
        globalvar.set_value("order_id_counter",
                            int(data.get("order_id_counter", 0)))
        globalvar.set_value("running", True)
        globalvar.set_value("riders", riders)
        globalvar.set_value("orders", list(orders_by_id.values()))
        globalvar.set_value("order_history",
                            list(data.get("order_history", [])))
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"malformed state file {path}: {exc}") from None
    logger.info("State loaded from %s", path)
