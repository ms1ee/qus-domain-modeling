"""Order management: creation, lifecycle queries and rider assignment."""

import logging
import math

from globalvar import get_value
from order_model import Order

logger = logging.getLogger("dispatch.order")


class OrderManager:
    """Creates and tracks all orders in the system.

    Attributes:
        orders: Every order created so far, in creation order.
    """

    def __init__(self):
        """Create an empty order manager."""
        self.orders = []

    def create_order(self, res_pos, cus_pos, start_time=None):
        """Create a pending order and register it.

        Args:
            res_pos: Restaurant coordinates ``[x, y]``.
            cus_pos: Customer coordinates ``[x, y]``.
            start_time: Optional creation tick.

        Returns:
            The newly created :class:`Order`.

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = Order(res_pos, cus_pos, start_time)
        self.orders.append(order)
        logger.info("order %s created", order.id)
        return order

    def pending_orders(self):
        """Return orders not yet assigned to any rider."""
        return [order for order in self.orders if order.status == "pending"]

    def active_orders(self):
        """Return orders that are not yet completed."""
        return [order for order in self.orders if order.status != "completed"]

    def completed_orders(self):
        """Return delivered orders."""
        return [order for order in self.orders if order.status == "completed"]

    def all_orders(self):
        """Return a copy of the full order list."""
        return list(self.orders)

    def get_order(self, order_id):
        """Return the order with ``order_id``, or ``None`` if not found."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None


def find_best_rider_for_order(order):
    """Choose the rider that should receive ``order``.

    The rider must first have the fewest active orders (load balancing).
    Among those, the rider closest to the restaurant by Euclidean distance
    ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)`` wins,
    with the rider ID as a deterministic tie-breaker.

    Args:
        order: The :class:`Order` to be assigned.

    Returns:
        The selected :class:`rider.Rider`.

    Raises:
        LookupError: If the system currently has no riders.
    """
    riders = get_value("riders") or []
    if not riders:
        raise LookupError("no riders available for assignment")
    min_load = min(len(rider.active_orders()) for rider in riders)
    candidates = [r for r in riders if len(r.active_orders()) == min_load]
    rx, ry = order.res_pos

    def sort_key(rider):
        distance = math.sqrt((rider.x - rx) ** 2 + (rider.y - ry) ** 2)
        return distance, rider.rider_id

    return min(candidates, key=sort_key)
