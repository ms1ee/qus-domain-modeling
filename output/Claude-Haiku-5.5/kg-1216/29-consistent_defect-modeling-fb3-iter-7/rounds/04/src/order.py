"""Order assignment and order management."""

import logging
import math

import globalvar
from order_model import Order

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Select the best rider for an order.

    Strategy (distance-first): the rider with the smallest Euclidean distance
    to the restaurant, sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2),
    is chosen. Ties are broken by the rider's current number of active orders
    (fewest first) and then by rider ID.

    Args:
        order: Order to be assigned.

    Returns:
        The chosen Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    best = None
    best_key = None
    for rider in riders:
        distance = math.sqrt(
            (rider.x - order.restaurant_x) ** 2 + (rider.y - order.restaurant_y) ** 2
        )
        key = (distance, len(rider.active_orders()), rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks orders.

    Attributes:
        orders: Every order ever created (history).
        pending: Orders waiting for a rider.
    """

    def __init__(self):
        """Create an empty order manager."""
        self.orders = []
        self.pending = []

    def create_order(self, res_pos, cus_pos):
        """Create an order and place it in the pending queue.

        Args:
            res_pos: Restaurant (x, y) input coordinates.
            cus_pos: Customer (x, y) input coordinates.

        Returns:
            The created Order.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        self.pending.append(order)
        return order

    def assign(self, order, rider):
        """Assign an order to a rider and remove it from the pending queue.

        Args:
            order: Order to assign.
            rider: Rider receiving the order.
        """
        rider.assign_order(order)
        if order in self.pending:
            self.pending.remove(order)

    def active_orders(self):
        """Return orders that have not been completed."""
        return [order for order in self.orders if order.is_active()]

    def completed_orders(self):
        """Return orders that have been delivered."""
        return [order for order in self.orders if not order.is_active()]
