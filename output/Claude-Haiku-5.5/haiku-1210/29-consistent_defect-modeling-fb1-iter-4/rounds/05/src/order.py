"""Order management: creation, rider assignment and completion tracking."""

import logging
import math

from globalvar import get_value
from order_model import STATUS_COMPLETED, STATUS_PENDING, Order

LOGGER = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Find the most suitable rider for an order (distance-first).

    Ranking criteria (lexicographic):
        1. Closest rider to the restaurant, using the Euclidean distance
           sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2).
        2. Fewest current (non-completed) orders as a tie-breaker.
        3. Rider ID (deterministic final tie-break).

    Args:
        order: Order to be assigned.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = get_value("riders", []) or []
    if not riders:
        return None
    rx, ry = order.restaurant_pos

    def ranking(rider):
        distance = math.hypot(rider.x - rx, rider.y - ry)
        load = rider.active_order_count()
        return (distance, load, rider.rider_id)

    return min(riders, key=ranking)


class OrderManager:
    """Creates, assigns and tracks orders.

    Attributes:
        orders: All orders created in this session, in creation order.
    """

    def __init__(self):
        """Create an empty order manager."""
        self.orders = []

    def create_order(self, res_pos, cus_pos):
        """Create a pending order and register it.

        Args:
            res_pos: ``(x, y)`` restaurant location (0-800).
            cus_pos: ``(x, y)`` customer location (0-800).

        Returns:
            The newly created Order.

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        return order

    def pending_orders(self):
        """Return orders that have not yet been assigned to a rider."""
        return [o for o in self.orders if o.status == STATUS_PENDING]

    def pending_count(self):
        """Return the number of unassigned orders."""
        return len(self.pending_orders())

    def completed_orders(self):
        """Return orders that have been delivered."""
        return [o for o in self.orders if o.status == STATUS_COMPLETED]

    def assign_order(self, order):
        """Assign an order to the best rider.

        The order is appended to ``rider.orders`` and ``order.assign_to`` is
        called with the rider's ID.

        Args:
            order: Pending order to assign.

        Returns:
            The Rider that received the order.

        Raises:
            RuntimeError: If no rider is available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            raise RuntimeError("no rider available for assignment")
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        LOGGER.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider
