"""JSON persistence for system state and configuration files."""

import json
import logging

import globalvar
from order_model import Order, set_next_order_id
from rider import Rider

logger = logging.getLogger(__name__)

STATE_VERSION = 1


def save_state(path):
    """Write funds, riders, orders and clock to a JSON file.

    Args:
        path (str): Destination file path.

    Raises:
        OSError: If the file cannot be written.
    """
    data = {
        "version": STATE_VERSION,
        "params": globalvar.get_value("params"),
        "funds": globalvar.get_value("funds"),
        "tick": globalvar.get_value("tick"),
        "rider_id_counter": globalvar.get_value("rider_id_counter"),
        "riders": [r.to_dict() for r in globalvar.get_value("riders")],
        "orders": [o.to_dict() for o in globalvar.get_value("orders")],
        "pending_order_ids": [o.id for o in
                              globalvar.get_value("pending_orders")],
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    logger.info("State saved to %s", path)


def load_state(path):
    """Restore funds, riders, orders and clock from a JSON file.

    Args:
        path (str): Source file path.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON content is malformed.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    orders = [Order.from_dict(d) for d in data.get("orders", [])]
    orders_by_id = {o.id: o for o in orders}
    max_id = max((o.id for o in orders), default=0)
    set_next_order_id(max_id + 1)

    riders = [Rider.from_dict(d, orders_by_id) for d in data.get("riders", [])]

    globalvar.set_value("params", data.get("params") or
                        globalvar.get_default_params())
    globalvar.set_value("funds", int(data.get("funds", 0)))
    globalvar.set_value("tick", int(data.get("tick", 0)))
    globalvar.set_value("rider_id_counter",
                        int(data.get("rider_id_counter", len(riders))))
    globalvar.set_value("riders", riders)
    globalvar.set_value("orders", orders)
    globalvar.set_value("pending_orders", [
        orders_by_id[i] for i in data.get("pending_order_ids", [])
        if i in orders_by_id])
    logger.info("State loaded from %s", path)


def load_config(path):
    """Load system parameters from a JSON configuration file.

    Keys missing from the file fall back to the defaults.

    Args:
        path (str): Configuration file path.

    Returns:
        dict: Complete parameter mapping.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON content is malformed.
    """
    params = globalvar.get_default_params()
    with open(path, "r", encoding="utf-8") as handle:
        overrides = json.load(handle)
    for key, value in overrides.items():
        if key in params:
            params[key] = int(value)
        else:
            logger.warning("Ignoring unknown config key '%s'", key)
    return params
