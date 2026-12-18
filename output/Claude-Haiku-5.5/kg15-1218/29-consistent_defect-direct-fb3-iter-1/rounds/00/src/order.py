"""Order management: creation, rider assignment and pending-order queries."""

import logging
import math

from globalvar import get_value, set_value
from order_model import Order

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Select the best rider for an order using a distance-first strategy.

    The primary criterion is the Euclidean distance between the rider's
    current position and the restaurant:
        sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)
    Ties are broken by the rider's number of active orders (fewest first),
    then by rider ID for determinism.

    Args:
        order: The Order that needs a rider.

    Returns:
        The selected Rider, or None when no riders exist.
    """
    riders = get_value("riders", []) or []
    if not riders:
        return None

    rest_x, rest_y = order.restaurant

    def rank(rider):
        distance = math.sqrt((rider.x - rest_x) ** 2 + (rider.y - rest_y) ** 2)
        return (distance, len(rider.active_orders()), rider.rider_id)

    return min(riders, key=rank)


class OrderManager:
    """Creates, assigns and queries delivery orders.

    All orders are stored in the global "orders" list so that the system
    manager and display module share the same data.
    """

    def __init__(self):
        """Ensure the global orders list exists."""
        if get_value("orders") is None:
            set_value("orders", [])

    @property
    def orders(self):
        """Return the list of all orders ever created."""
        return get_value("orders", [])

    def create_order(self, res_pos, cus_pos):
        """Create a new order and register it.

        Args:
            res_pos: Restaurant ``(x, y)`` in range 0-800.
            cus_pos: Customer ``(x, y)`` in range 0-800.

        Returns:
            The newly created Order.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        logger.info("Created order %s", order.id)
        return order

    def assign_order(self, order):
        """Assign an order to the best available rider.

        Args:
            order: The Order to assign.

        Returns:
            The Rider that received the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("No rider available for order %s", order.id)
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Assigned order %s to rider %s", order.id, rider.rider_id)
        return rider

    def pending_orders(self):
        """Return orders that have not yet been assigned to a rider."""
        return [o for o in self.orders
                if o.rider_id is None and o.status != "completed"]

    def completed_orders(self):
        """Return orders that have been delivered."""
        return [o for o in self.orders if o.status == "completed"]

    def get_order(self, order_id):
        """Return the order with the given ID, or None.

        Args:
            order_id: Order identifier.

        Returns:
            The matching Order or None.
        """
        for order in self.orders:
            if order.id == order_id:
                return order
        return None
