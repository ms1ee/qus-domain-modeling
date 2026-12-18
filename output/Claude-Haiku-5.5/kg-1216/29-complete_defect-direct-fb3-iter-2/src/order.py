"""Order dispatch: rider selection, order submission and pending order handling."""

import logging
import math

from globalvar import get_value
from order_model import STATUS_PENDING, Order, validate_coordinate
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

LOAD_PENALTY = 150
DEFAULT_MAX_ORDERS = 3


def _config(key, default):
    """Read a value from the system configuration."""
    config = get_value("config", {}) or {}
    return config.get(key, default)


def find_best_rider_for_order(order):
    """Select the best rider for an order.

    The score is the distance from the rider's current position to the
    restaurant plus a load penalty for each order already assigned. Closer
    riders are preferred, and busy riders are avoided, which balances the
    load. Riders at the maximum order load are skipped.

    Args:
        order: The Order to be assigned.

    Returns:
        The chosen Rider, or None if no rider can accept the order.
    """
    riders = get_value("riders", []) or []
    max_orders = int(_config("max_orders_per_rider", DEFAULT_MAX_ORDERS))
    res_x, res_y = order.res_pos
    best = None
    best_key = None
    for rider in riders:
        load = len(rider.orders)
        if load >= max_orders:
            continue
        distance = abs(rider.x - res_x) + abs(rider.y - res_y)
        key = (distance + LOAD_PENALTY * load, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Coordinates order creation, assignment and completion tracking."""

    def __init__(self, system):
        """Create the manager.

        Args:
            system: The SystemManager used for recruitment and funds.
        """
        self.system = system

    def submit(self, res_x, res_y, cus_x, cus_y):
        """Create an order, recruit if needed, and assign the nearest rider.

        Args:
            res_x: Restaurant x coordinate (0-800).
            res_y: Restaurant y coordinate (0-800).
            cus_x: Customer x coordinate (0-800).
            cus_y: Customer y coordinate (0-800).

        Returns:
            Dictionary with keys:
                "order": the created Order.
                "rider": the assigned Rider, or None if none is available.
                "new_rider": True if a rider was recruited for this order.
                "route": list of (x, y) waypoints from the rider's position.
                "eta": estimated ticks until delivery, or None.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        for value in (res_x, res_y, cus_x, cus_y):
            validate_coordinate(value)

        new_rider = self.system.try_recruit()
        order = Order((res_x, res_y), (cus_x, cus_y))
        get_value("orders").append(order)

        rider = find_best_rider_for_order(order)
        route = []
        eta = None
        if rider is not None:
            order.assign_to(rider.rider_id)
            route = PathPlanner.plan_route((rider.x, rider.y),
                                           [order.res_pos, order.cus_pos])
            length = PathPlanner.path_length((rider.x, rider.y), route)
            eta = math.ceil(length / max(rider.speed, 1))
        else:
            logger.warning("No rider available for order %d; left pending", order.id)
        return {
            "order": order,
            "rider": rider,
            "new_rider": new_rider,
            "route": route,
            "eta": eta,
        }

    def dispatch_pending(self):
        """Try to assign every pending order, recruiting riders if funds allow.

        Returns:
            Number of orders that were assigned during this call.
        """
        assigned = 0
        for order in get_value("orders", []):
            if order.status != STATUS_PENDING:
                continue
            rider = find_best_rider_for_order(order)
            if rider is None and self.system.try_recruit():
                rider = find_best_rider_for_order(order)
            if rider is not None:
                order.assign_to(rider.rider_id)
                assigned += 1
        return assigned

    def all_orders(self):
        """Return every order created in this session."""
        return list(get_value("orders", []))

    def active_orders(self):
        """Return orders that have not been completed yet."""
        return [o for o in get_value("orders", []) if o.status != "completed"]

    def completed_orders(self):
        """Return orders that have been delivered."""
        return [o for o in get_value("orders", []) if o.status == "completed"]
