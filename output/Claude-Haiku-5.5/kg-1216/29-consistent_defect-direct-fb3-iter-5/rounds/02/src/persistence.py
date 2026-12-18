"""JSON persistence of system parameters, riders and order history."""

import json
import logging
import os

import config
import globalvar

logger = logging.getLogger(__name__)


def build_snapshot():
    """Build a JSON-serializable snapshot of the whole simulation.

    Returns:
        Dictionary with ``config``, ``system``, ``riders`` and ``orders``.
    """
    return {
        "config": {
            "map_size": config.MAP_SIZE,
            "grid_cell_size": config.GRID_CELL_SIZE,
            "start_funds": config.START_FUNDS,
            "recruit_min_funds": config.RECRUIT_MIN_FUNDS,
            "recruit_cost": config.RECRUIT_COST,
            "rider_speed": config.RIDER_SPEED,
        },
        "system": {
            "funds": globalvar.get_value("funds", 0),
            "tick": globalvar.get_value("tick", 0),
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "order_counter": globalvar.get_value("order_counter", 0),
        },
        "riders": [rider.to_dict() for rider in globalvar.get_value("riders", [])],
        "orders": [order.to_dict() for order in globalvar.get_value("orders", [])],
    }


def save_state(path=config.STATE_FILE):
    """Write the simulation snapshot to ``path`` as JSON.

    The file is written to a temporary name and then atomically replaced to
    avoid leaving a corrupted file on failure.

    Args:
        path: Destination file path.

    Returns:
        The path that was written.

    Raises:
        OSError: If the file cannot be written.
    """
    snapshot = build_snapshot()
    temp_path = path + ".tmp"
    try:
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(snapshot, handle, indent=2)
        os.replace(temp_path, path)
    except OSError:
        logger.exception("Failed to save state to %s", path)
        raise
    logger.info("State saved to %s", path)
    return path
