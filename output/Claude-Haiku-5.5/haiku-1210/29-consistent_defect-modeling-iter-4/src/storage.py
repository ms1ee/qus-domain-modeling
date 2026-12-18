"""JSON export of system parameters, riders and order history."""

import json
from typing import Any, Dict

from order_model import Order, MAP_SIZE, GRID_CELL
from rider import Rider, RIDER_SPEED
from system import RECRUIT_COST, RECRUIT_FUND_THRESHOLD, SystemManager


def order_to_dict(order: Order) -> Dict[str, Any]:
    """Convert an order into a JSON-serialisable dict."""
    return {
        "id": order.id,
        "restaurant": [order.restaurant_x, order.restaurant_y],
        "customer": [order.customer_x, order.customer_y],
        "start_time": order.start_time,
        "completion_time": order.completion_time,
        "distance": order.distance,
        "status": order.status,
        "rider_id": order.rider_id,
    }


def rider_to_dict(rider: Rider) -> Dict[str, Any]:
    """Convert a rider and its order history into a dict."""
    return {
        "rider_id": rider.rider_id,
        "x": rider.x,
        "y": rider.y,
        "speed": rider.speed,
        "state": rider.state,
        "special_case": rider.special_case,
        "orders": [order_to_dict(o) for o in rider.orders],
        "log": rider.log,
    }


def build_state(manager: SystemManager) -> Dict[str, Any]:
    """Build the full JSON-ready snapshot of the system."""
    return {
        "config": {
            "map_size": MAP_SIZE,
            "cell_size": GRID_CELL,
            "rider_speed": RIDER_SPEED,
            "recruit_cost": RECRUIT_COST,
            "recruit_fund_threshold": RECRUIT_FUND_THRESHOLD,
        },
        "funds": manager.funds,
        "tick": manager.tick,
        "rider_id_counter": manager.rider_id_counter,
        "riders": [rider_to_dict(r) for r in manager.riders],
        "pending_order_ids": [o.id for o in manager.orders.pending_orders],
        "orders": [order_to_dict(o) for o in manager.orders.all_orders],
    }


def save_state(path: str, manager: SystemManager) -> None:
    """Write the current system state to a JSON file.

    Args:
        path: Destination file path.
        manager: The SystemManager to export.

    Raises:
        OSError: If the file cannot be written.
    """
    data = build_state(manager)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
