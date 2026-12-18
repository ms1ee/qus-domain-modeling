"""JSON persistence for system state and order history."""

import json
import logging
import os

import globalvar
from config import PARAMS
from order import OrderManager
from system import SystemManager

logger = logging.getLogger("dispatch.persistence")


def save_state(path=None):
    """Write funds, clock, riders, orders and parameters to a JSON file.

    The file is written to a temporary name first and then moved into place
    so an interrupted save never corrupts the previous state file.

    Args:
        path: Destination file path; defaults to ``PARAMS["state_file"]``.

    Returns:
        The path that was written.
    """
    path = path or PARAMS["state_file"]
    data = {
        "time": SystemManager.current_time(),
        "funds": SystemManager.funds(),
        "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
        "riders": [r.snapshot() for r in SystemManager.riders()],
        "orders": [o.to_dict() for o in OrderManager.all_orders()],
        "parameters": dict(PARAMS),
    }
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    os.replace(tmp_path, path)
    logger.info("State saved to %s", path)
    return path
