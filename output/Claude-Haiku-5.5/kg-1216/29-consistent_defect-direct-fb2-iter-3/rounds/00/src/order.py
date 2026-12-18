"""Order management: creation, distance-first assignment and bookkeeping."""

import logging
import math

import globalvar
from order_model import Order

logger = logging.getLogger("dispatch.order")

# Maximum number of unfinished orders a single rider may carry.  When every
# rider is at capacity, new orders stay pending and trigger recruitment.
MAX_ACTIVE_ORDERS_PER_RIDER = 3


def _riders():
    """Return the current rider list from the global store."""
    return globalvar.get_value("riders", []) or []


def find_best_rider_for_order(order):
    """Find the best rider to serve an order.

    Strategy (distance-first):
        1. Only riders below the per-rider capacity are considered.
        2. The rider with the smallest Euclidean distance
           ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)``
           to the restaurant is preferred.
        3. Ties are broken by fewest current active orders, then rider id.

    Args:
        order: The ``Order`` to be assigned.

    Returns:
        The selected ``Rider``, or None if no rider can take the order.
    """
    rest_x, rest_y = order.res_pos
    best_rider = None
    best_key = None
    for rider in _riders():
        load = len(rider.active_orders())
        if load >= MAX_ACTIVE_ORDERS_PER_RIDER:
            continue
        distance = math.hypot(rider.x - rest_x, rider.y - rest_y)
        key = (distance, load, rider.rider_id)
        if best_key is None or key < best_key:
            best_rider = rider
            best_key = key
    return best_rider


class OrderManager:
    """Creates, assigns and tracks orders.

    Orders are stored in the global ``"orders"`` list and unassigned orders in
    the global ``"pending_orders"`` list.
    """

    def _orders(self):
        """Return the global order list, creating it when missing."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders

    def _pending(self):
        """Return the global pending-order list, creating it when missing."""
        pending = globalvar.get_value("pending_orders")
        if pending is None:
            pending = []
            globalvar.set_value("pending_orders", pending)
        return pending

    def create_order(self, restaurant_x, restaurant_y, customer_x, customer_y):
        """Create a new order and place it in the pending queue.

        Args:
            restaurant_x, restaurant_y: Restaurant coordinates (0-1000).
            customer_x, customer_y: Customer coordinates (0-1000).

        Returns:
            The newly created ``Order``.

        Raises:
            TypeError, ValueError: If any coordinate is invalid.
        """
        order = Order((restaurant_x, restaurant_y), (customer_x, customer_y))
        self._orders().append(order)
        self._pending().append(order)
        logger.info("created order %s", order.id)
        return order

    def pending_orders(self):
        """Return a copy of the list of unassigned orders."""
        return list(self._pending())

    def all_orders(self):
        """Return a copy of every order ever created (history included)."""
        return list(self._orders())

    def get_order(self, order_id):
        """Return the order with ``order_id`` or None."""
        for order in self._orders():
            if order.id == order_id:
                return order
        return None

    def assign_pending(self):
        """Assign pending orders to the best available riders.

        Returns:
            List of ``(order, rider)`` tuples for orders assigned in this call.
        """
        assigned = []
        pending = self._pending()
        for order in list(pending):
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            order.assign_to(rider.rider_id)
            rider.orders.append(order)
            pending.remove(order)
            assigned.append((order, rider))
            logger.info("order %s assigned to rider %s", order.id, rider.rider_id)
        return assigned
