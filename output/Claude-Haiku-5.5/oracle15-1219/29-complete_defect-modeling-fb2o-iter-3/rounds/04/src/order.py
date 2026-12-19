"""Order management: rider selection and order lifecycle bookkeeping."""

import logging

import globalvar
from order_model import Order

logger = logging.getLogger(__name__)

LOAD_PENALTY = 150
MAX_ORDERS_PER_RIDER = 3


def _manhattan(x1, y1, x2, y2):
    """Return the Manhattan distance between two points."""
    return abs(x1 - x2) + abs(y1 - y2)


def find_best_rider_for_order(order):
    """Select the rider that should receive an order.

    Strategy is distance-first: the rider closest to the restaurant wins.
    Each already-assigned order adds ``LOAD_PENALTY`` to a rider's cost so
    that work is spread across riders (competitive, load-balancing
    assignment). Riders already at ``MAX_ORDERS_PER_RIDER`` are skipped.
    Ties are broken by the lower rider id.

    Args:
        order: Order to be assigned.

    Returns:
        The selected Rider, or None if no rider can accept the order.
    """
    riders = globalvar.get_value("riders") or []
    best = None
    best_key = None
    for rider in riders:
        if len(rider.orders) >= MAX_ORDERS_PER_RIDER:
            continue
        distance = _manhattan(rider.x, rider.y,
                              order.restaurant_x, order.restaurant_y)
        key = (distance + LOAD_PENALTY * len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks orders.

    Attributes:
        orders: Full order history, including completed orders.
        pending: Orders waiting for a rider to become available.
        order_counter: Number of orders created.
    """

    def __init__(self):
        """Create an empty order manager."""
        self.orders = []
        self.pending = []
        self.order_counter = 0

    def create_order(self, res_pos, cus_pos):
        """Create an order and queue it for assignment.

        Args:
            res_pos: ``(x, y)`` restaurant location.
            cus_pos: ``(x, y)`` customer location.

        Returns:
            The newly created Order.

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        self.pending.append(order)
        self.order_counter += 1
        logger.info("Created order %s", order.id)
        return order

    def assign_order(self, order):
        """Assign an order to the best available rider.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order, or None.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def assign_pending(self):
        """Try to assign every queued order.

        Returns:
            List of ``(order, rider)`` tuples for orders assigned now.
        """
        assigned = []
        for order in list(self.pending):
            rider = self.assign_order(order)
            if rider is None:
                break
            self.pending.remove(order)
            assigned.append((order, rider))
        return assigned

    def get_order(self, order_id):
        """Return the order with ``order_id`` or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None
