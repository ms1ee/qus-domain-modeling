"""Order assignment and order lifecycle management.

``find_best_rider_for_order`` implements the distance-first assignment
strategy: the nearest rider wins, with a load penalty per active order so
that busy riders do not monopolise new work (competitive load balancing).
"""

import logging

from globalvar import get_value
from grid import manhattan
from order_model import Order

logger = logging.getLogger(__name__)

LOAD_PENALTY = 100  # distance-equivalent cost added per active order


def find_best_rider_for_order(order):
    """Return the most suitable rider for ``order``.

    Riders are ranked by ``distance + LOAD_PENALTY * active_orders`` between
    the rider and the restaurant, so the closest rider is preferred unless it
    is already heavily loaded.

    Args:
        order: The ``Order`` to be assigned.

    Returns:
        The chosen ``Rider``, or None if no rider is available.
    """
    riders = get_value("riders", []) or []
    best = None
    best_key = None
    for rider in riders:
        distance = manhattan((rider.x, rider.y), order.restaurant_pos)
        key = (distance + LOAD_PENALTY * len(rider.orders), distance, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    if best is None:
        logger.debug("No rider available for order %d", order.id)
    return best


class OrderManager:
    """Creates, assigns and tracks delivery orders."""

    def __init__(self):
        """Create an empty order manager."""
        self.order_count = 0
        self.orders = []
        self.pending = []

    def create_order(self, res_pos, cus_pos):
        """Create a new order and queue it for assignment.

        Args:
            res_pos: ``(x, y)`` restaurant location (0-800).
            cus_pos: ``(x, y)`` customer location (0-800).

        Returns:
            The created ``Order``.
        """
        order = Order(res_pos, cus_pos)
        self.order_count += 1
        self.orders.append(order)
        self.pending.append(order)
        logger.info("Order %d created", order.id)
        return order

    def assign(self, order, rider):
        """Assign ``order`` to ``rider`` by appending it to the rider's list."""
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)

    def dispatch_pending(self):
        """Try to assign every pending order to its best rider.

        Returns:
            List of orders that were assigned during this call.
        """
        assigned = []
        remaining = []
        for order in self.pending:
            rider = find_best_rider_for_order(order)
            if rider is None:
                remaining.append(order)
                continue
            self.assign(order, rider)
            assigned.append(order)
        self.pending = remaining
        return assigned
