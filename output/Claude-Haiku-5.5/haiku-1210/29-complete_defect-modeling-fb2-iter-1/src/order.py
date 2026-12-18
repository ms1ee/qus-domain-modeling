"""Order management: creation, rider assignment and best-rider search."""

import logging
from typing import TYPE_CHECKING

import globalvar
from order_model import Order

if TYPE_CHECKING:  # pragma: no cover
    from rider import Rider

logger = logging.getLogger(__name__)

LOAD_PENALTY_PER_ORDER = 100


def find_best_rider_for_order(order):
    """Select the best rider for an order.

    Distance is the primary criterion: the rider closest to the restaurant
    is preferred. Each order already queued on a rider adds a load penalty,
    which balances work across riders when distances are similar.

    Args:
        order: The Order to be assigned.

    Returns:
        The chosen Rider, or None if no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    best = None
    best_key = None
    rest_x, rest_y = order.restaurant_pos
    for rider in riders:
        distance = abs(rider.x - rest_x) + abs(rider.y - rest_y)
        load = len(rider.orders)
        key = (distance + load * LOAD_PENALTY_PER_ORDER, distance, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks orders.

    Attributes:
        orders: Every order created in this session (history included).
    """

    def __init__(self):
        """Create an empty order manager."""
        self.orders = []

    def create_order(self, res_pos, cus_pos):
        """Create and register a new order.

        Args:
            res_pos: ``(restaurant_x, restaurant_y)``.
            cus_pos: ``(customer_x, customer_y)``.

        Returns:
            The created Order.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        logger.info("Order #%d created", order.id)
        return order

    def assign_order(self, order):
        """Assign an order to the best available rider.

        Args:
            order: The Order to assign.

        Returns:
            The rider that received the order.

        Raises:
            RuntimeError: If no rider is available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            raise RuntimeError("no rider is available to take this order")
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        return rider

    def active_orders(self):
        """Return orders that have not yet been delivered."""
        return [o for o in self.orders if not o.is_completed]

    def get_order(self, order_id):
        """Return the order with the given ID, or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None
