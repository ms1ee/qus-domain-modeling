"""Order assignment and order lifecycle management."""

import logging
import math

from globalvar import get_value
from order_model import (
    Order,
    STATUS_COMPLETED,
    STATUS_CREATED,
)

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Choose the rider that should receive ``order``.

    The strategy is distance-first: the rider closest to the restaurant
    (Euclidean distance) wins.  When distances are equal, the rider with the
    fewest active (non-completed) orders is preferred.

    Args:
        order: Order whose restaurant location is used as the reference point.

    Returns:
        Rider | None: The selected rider, or None when no rider exists.
    """
    riders = get_value("riders") or []
    best = None
    best_key = None
    for rider in riders:
        distance = math.hypot(rider.x - order.restaurant_x,
                              rider.y - order.restaurant_y)
        key = (distance, rider.active_order_count())
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns, and tracks orders.

    Attributes:
        orders (list[Order]): Every order created in this session.
    """

    def __init__(self):
        """Create an empty order manager."""
        self.orders = []

    def create_order(self, restaurant_pos, customer_pos):
        """Create and register a new order.

        Args:
            restaurant_pos: (x, y) restaurant location.
            customer_pos: (x, y) customer location.

        Returns:
            Order: The newly created order in the ``created`` state.
        """
        order = Order(restaurant_pos, customer_pos)
        self.orders.append(order)
        logger.info("Order #%d created", order.id)
        return order

    def assign_order(self, order):
        """Assign ``order`` to the best rider.

        Args:
            order: Order to assign.

        Returns:
            Rider | None: The rider that accepted the order, or None when no
            rider is available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order #%d assigned to rider #%d", order.id, rider.rider_id)
        return rider

    def remove_order(self, order):
        """Remove an order that could not be assigned.

        Args:
            order: Order to remove from the history.
        """
        if order in self.orders:
            self.orders.remove(order)

    def pending_orders(self):
        """Return orders that are still waiting for assignment."""
        return [o for o in self.orders if o.status == STATUS_CREATED]

    def active_orders(self):
        """Return orders that are not yet completed."""
        return [o for o in self.orders if o.status != STATUS_COMPLETED]

    def completed_orders(self):
        """Return delivered orders."""
        return [o for o in self.orders if o.status == STATUS_COMPLETED]
