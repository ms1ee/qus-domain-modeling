"""Order assignment and order lifecycle management."""

import logging
import math

import globalvar
from order_model import ORDER_PENDING, Order

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Select the most suitable rider for ``order``.

    Strategy (distance-first): the rider with the smallest Euclidean distance
    to the restaurant wins, ``sqrt((rider_x - restaurant_x)^2 +
    (rider_y - restaurant_y)^2)``. Ties are broken by the rider with fewer
    active orders, then by lower rider ID.

    Args:
        order: Order whose ``res_pos`` determines the pickup location.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    best = None
    best_key = None
    rest_x, rest_y = order.res_pos
    for rider in riders:
        distance = math.hypot(rider.x - rest_x, rider.y - rest_y)
        key = (distance, len(rider.active_orders()), rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, queues, assigns and tracks orders."""

    def create_order(self, restaurant, customer):
        """Create an order from restaurant and customer coordinates.

        Args:
            restaurant: [x, y] restaurant location.
            customer: [x, y] customer location.

        Returns:
            A new Order (not yet queued).
        """
        return Order(restaurant, customer)

    def submit(self, order):
        """Register ``order`` and place it in the pending queue."""
        globalvar.get_value("all_orders").append(order)
        globalvar.get_value("pending_orders").append(order)
        logger.info("order %s submitted", order.id)

    def pending_orders(self):
        """Return the list of orders waiting for assignment."""
        return globalvar.get_value("pending_orders")

    def all_orders(self):
        """Return every order created in this session (history included)."""
        return globalvar.get_value("all_orders")

    def assign(self, order):
        """Assign a pending order to the best rider.

        The order is appended to the rider's ``orders`` list; the rider's
        state transition happens on its next ``move()``.

        Args:
            order: Pending order to assign.

        Returns:
            The rider that received the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("no rider available for order %s", order.id)
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        pending = self.pending_orders()
        if order in pending:
            pending.remove(order)
        return rider

    def find_order(self, order_id):
        """Return the order with ``order_id`` or None."""
        for order in self.all_orders():
            if order.id == order_id:
                return order
        return None

    def count_pending(self):
        """Return how many orders are still waiting for a rider."""
        return sum(1 for o in self.pending_orders()
                   if o.status == ORDER_PENDING)
