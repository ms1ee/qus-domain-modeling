"""JSON persistence of system parameters, riders and order history."""

import json
import logging
import os
import tempfile

import globalvar
from config import (
    CELL_SIZE,
    GRID_SIZE,
    INITIAL_FUNDS,
    LOAD_PENALTY,
    MAX_ORDERS_PER_RIDER,
    MAX_RIDERS,
    NEARBY_THRESHOLD,
    RIDER_COST,
)
from order_model import Order, set_next_order_id
from rider import Rider

logger = logging.getLogger(__name__)

FORMAT_VERSION = 1


def _config_snapshot():
    """Return the system parameters recorded alongside the state."""
    return {
        "grid_size": GRID_SIZE,
        "cell_size": CELL_SIZE,
        "initial_funds": INITIAL_FUNDS,
        "rider_cost": RIDER_COST,
        "max_riders": MAX_RIDERS,
        "max_orders_per_rider": MAX_ORDERS_PER_RIDER,
        "nearby_threshold": NEARBY_THRESHOLD,
        "load_penalty": LOAD_PENALTY,
    }


def save_state(path):
    """Write the current system state to ``path`` as JSON atomically.

    Args:
        path: Destination file path.

    Raises:
        OSError: If the file cannot be written.
    """
    data = {
        "version": FORMAT_VERSION,
        "config": _config_snapshot(),
        "funds": globalvar.get_value("funds", 0),
        "tick": globalvar.get_value("tick", 0),
        "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
        "riders": [r.to_dict() for r in globalvar.get_value("riders", [])],
        "orders": [o.to_dict() for o in globalvar.get_value("orders", [])],
    }
    directory = os.path.dirname(os.path.abspath(path))
    fd, tmp_path = tempfile.mkstemp(dir=directory, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(tmp_path, path)
    except OSError:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise
    logger.info("State saved to %s", path)


def load_state(path):
    """Restore system state from a JSON file written by ``save_state``.

    The file is fully parsed and validated before any global value is
    changed, so a broken file leaves the current state untouched.

    Args:
        path: Source file path.

    Returns:
        True if state was loaded, False if the file does not exist.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or missing required fields.
    """
    if not os.path.exists(path):
        return False
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    try:
        funds = int(data["funds"])
        tick = int(data["tick"])
        counter = int(data["rider_id_counter"])
        orders = [Order.from_dict(d) for d in data.get("orders", [])]
        by_id = {order.id: order for order in orders}

        riders = []
        for rd in data.get("riders", []):
            rider = Rider(int(rd["rider_id"]))
            rider.x = int(rd["x"])
            rider.y = int(rd["y"])
            rider.speed = int(rd["speed"])
            rider.state = int(rd["state"])
            rider.special_case = bool(rd.get("special_case", False))
            rider.log = list(rd.get("log", []))
            rider.orders = [
                by_id[oid] for oid in rd.get("order_ids", []) if oid in by_id
            ]
            riders.append(rider)
    except (KeyError, TypeError) as exc:
        raise ValueError(f"invalid state file {path}: {exc}") from exc

    for rider in riders:
        rider.resume_route()

    globalvar.set_value("funds", funds)
    globalvar.set_value("tick", tick)
    globalvar.set_value("rider_id_counter", counter)
    globalvar.set_value("riders", riders)
    globalvar.set_value("orders", orders)
    next_id = max((o.id for o in orders), default=0) + 1
    set_next_order_id(next_id)
    logger.info("State loaded from %s", path)
    return True
