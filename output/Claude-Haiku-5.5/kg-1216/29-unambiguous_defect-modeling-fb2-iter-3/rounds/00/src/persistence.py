"""Persistence of system parameters, riders and order history as JSON."""

import json
import logging

import config
import globalvar

logger = logging.getLogger(__name__)


def build_snapshot(system):
    """Build a JSON-serialisable snapshot of the current system state.

    Args:
        system (SystemManager): The system to snapshot.

    Returns:
        dict: Configuration, system values, riders and orders.
    """
    return {
        "config": {
            "map_size": config.MAP_SIZE,
            "cell_size": config.CELL_SIZE,
            "grid_dimension": config.GRID_DIMENSION,
            "initial_funds": config.INITIAL_FUNDS,
            "recruitment_cost": config.RECRUITMENT_COST,
            "max_riders": config.MAX_RIDERS,
            "default_rider_speed": config.DEFAULT_RIDER_SPEED,
        },
        "system": {
            "funds": system.funds,
            "rider_id_counter": system.rider_id_counter,
            "tick": system.tick,
        },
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
            for r in system.riders
        ],
        "orders": [o.to_dict() for o in globalvar.get_value("orders", [])],
    }


def save_state(system, path=config.STATE_FILE):
    """Write the system snapshot to a JSON file.

    Args:
        system (SystemManager): The system to save.
        path (str): Destination file path.

    Returns:
        str: The path written.

    Raises:
        OSError: If the file cannot be written.
    """
    snapshot = build_snapshot(system)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(snapshot, handle, indent=2)
    logger.info("State saved to %s", path)
    return path
