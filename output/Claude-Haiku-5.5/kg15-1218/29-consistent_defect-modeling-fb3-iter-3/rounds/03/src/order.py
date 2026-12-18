"""Order management and rider assignment.

Assignment strategy: among the riders with the fewest active orders, the
rider closest to the restaurant (Euclidean distance) receives the order.
"""

import logging

import globalvar
from constants import ORDER_COMPLETED
from order_model import Order
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.order")


def active_load(rider):
    """Return the number of unfinished orders assigned to ``rider``."""
    return len(rider.active_orders())


def find_best_rider_for_order(order):
    """Find the rider that should receive ``order``.

    The candidate set is the riders with the minimum number of active orders.
    Among those, the rider with the smallest distance
    ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)`` wins.

    Args:
        order: The Order that needs a rider.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    min_load = min(active_load(r) for r in riders)
    candidates = [r for r in riders if active_load(r) == min_load]
    return min(
        candidates,
        key=lambda r: PathPlanner.euclidean(r.position, order.restaurant_pos),
    )


class OrderManager:
    """Creates, assigns and tracks orders.

    Attributes:
        next_order_id: Identifier to be given to the next created order.
        orders: All orders created in this session.
    """

    def __init__(self):
        """Create an empty order manager."""
        self.next_order_id = 1
        self.orders = []

    def create_order(self, res_pos, cus_pos):
        """Create and register a new order.

        Args:
            res_pos: (x, y) restaurant location.
            cus_pos: (x, y) customer location.

        Returns:
            The created Order (status pending).
        """
        order = Order(res_pos, cus_pos, order_id=self.next_order_id)
        self.next_order_id += 1
        self.orders.append(order)
        logger.info("Created order %d", order.id)
        return order

    def assign_order(self, order):
        """Assign ``order`` to the best rider.

        The order is appended to ``rider.orders`` and stamped with the
        current tick as its start time.

        Args:
            order: The pending Order.

        Returns:
            The Rider that received the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        order.start_time = int(globalvar.get_value("current_tick", 0) or 0)
        rider.orders.append(order)
        logger.info("Assigned order %d to rider %d", order.id, rider.rider_id)
        return rider

    def completed_orders(self):
        """Return all completed orders."""
        return [o for o in self.orders if o.status == ORDER_COMPLETED]
