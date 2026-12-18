"""JSON snapshots of system parameters, riders and order history."""

import json
from typing import Any, Dict


def snapshot(system) -> Dict[str, Any]:
    """Build a JSON-serialisable snapshot of the system.

    Args:
        system: The ``SystemManager`` instance.

    Returns:
        A dict with ``system``, ``riders`` and ``orders`` sections.
    """
    riders = [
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
    ]
    orders = [
        o.to_dict()
        for o in system.order_manager.completed_orders
        + system.order_manager.pending_orders
    ]
    return {
        "system": {
            "funds": system.funds,
            "rider_id_counter": system.rider_id_counter,
            "tick": system.tick_count,
            "running_state": system.running_state,
        },
        "riders": riders,
        "orders": orders,
    }


def save_snapshot(system, path: str) -> None:
    """Write the system snapshot to ``path`` as JSON.

    Args:
        system: The ``SystemManager`` instance.
        path: Destination file path.

    Raises:
        OSError: If the file cannot be written.
    """
    data = snapshot(system)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
