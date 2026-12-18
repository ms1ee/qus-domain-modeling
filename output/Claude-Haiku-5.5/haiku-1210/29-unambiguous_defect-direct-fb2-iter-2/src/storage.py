"""JSON persistence of system parameters, riders and order history."""

import json
import logging

from globalvar import (
    CELL_SIZE,
    DELIVERY_FEE,
    GRID_SIZE,
    INITIAL_FUNDS,
    MAX_LOAD,
    MAX_RIDERS,
    RECRUIT_COST,
    get_value,
)

logger = logging.getLogger(__name__)


def save_state(path):
    """Write configuration, riders and orders to a JSON file.

    Args:
        path (str): Destination file path.

    Returns:
        str: The path that was written.

    Raises:
        OSError: If the file cannot be written.
    """
    data = {
        "config": {
            "grid_size": GRID_SIZE,
            "cell_size": CELL_SIZE,
            "initial_funds": INITIAL_FUNDS,
            "recruit_cost": RECRUIT_COST,
            "delivery_fee": DELIVERY_FEE,
            "max_riders": MAX_RIDERS,
            "max_load": MAX_LOAD,
        },
        "system": {
            "tick": get_value("tick", 0),
            "funds": get_value("funds", 0),
            "rider_id_counter": get_value("rider_id_counter", 0),
        },
        "riders": [r.to_dict() for r in get_value("riders", []) or []],
        "orders": [o.to_dict() for o in get_value("orders", []) or []],
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    logger.info("State saved to %s", path)
    return path
