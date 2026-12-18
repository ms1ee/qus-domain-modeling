"""JSON persistence for system parameters, riders and order history."""

import json
import logging
import os
import tempfile

logger = logging.getLogger("dispatch.persistence")


def build_state(system):
    """Build a JSON-serialisable snapshot of the system.

    Args:
        system: A SystemManager instance.

    Returns:
        Dict with funds, tick, settings, riders (with logs) and orders.
    """
    riders = []
    for rider in system.riders:
        riders.append({
            "rider_id": rider.rider_id,
            "x": rider.x,
            "y": rider.y,
            "speed": rider.speed,
            "state": rider.state,
            "special_case": rider.special_case,
            "orders": [order.id for order in rider.orders],
            "log": list(rider.log),
        })
    return {
        "funds": system.funds,
        "current_tick": system.current_tick,
        "rider_id_counter": system.rider_id_counter,
        "settings": dict(system.settings),
        "riders": riders,
        "orders": [order.to_dict() for order in system.order_manager.orders],
    }


def save_state(system, path):
    """Write the system snapshot to ``path`` atomically.

    Args:
        system: A SystemManager instance.
        path: Destination JSON file.

    Returns:
        True on success, False on failure (the error is logged).
    """
    state = build_state(system)
    directory = os.path.dirname(os.path.abspath(path))
    tmp_path = None
    try:
        fd, tmp_path = tempfile.mkstemp(dir=directory, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(state, handle, indent=2)
        os.replace(tmp_path, path)
        return True
    except (OSError, TypeError, ValueError) as exc:
        logger.error("Failed to save state to %s: %s", path, exc)
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        return False
