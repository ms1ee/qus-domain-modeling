"""Order assignment: nearest-rider selection and order dispatching."""

import logging
import math

import globalvar
from order_model import Order

logger = logging.getLogger(__name__)


def _list(key):
    """Return the list stored under ``key``, creating it when missing."""
    value = globalvar.get_value(key)
    if value is None:
        value = []
        globalvar.set_value(key, value)
    return value


def find_best_rider_for_order(order):
    """Return the rider closest to the order's restaurant.

    Distance is Euclidean: ``sqrt((rx - res_x)^2 + (ry - res_y)^2)``. Ties are
    broken by the smaller number of queued orders (load balancing) and then
    by rider id.

    Args:
        order: The order to assign.

    Returns:
        The best Rider, or None when no riders exist.
    """
    riders = _list("riders")
    if not riders:
        return None
    rx, ry = order.res_pos
    best = None
    best_key = None
    for rider in riders:
        distance = math.hypot(rider.x - rx, rider.y - ry)
        key = (distance, len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks orders."""

    def create_order(self, res_pos, cus_pos):
        """Create a new pending order and register it globally.

        Args:
            res_pos: Restaurant ``(x, y)``.
            cus_pos: Customer ``(x, y)``.

        Returns:
            The created Order.

        Raises:
            ValueError: On invalid coordinates.
        """
        order = Order(res_pos, cus_pos)
        _list("orders").append(order)
        _list("pending_orders").append(order)
        logger.info("Created order %d", order.id)
        return order

    def pending_orders(self):
        """Return a copy of the list of unassigned orders."""
        return list(_list("pending_orders"))

    def all_orders(self):
        """Return a copy of the list of every order ever created."""
        return list(_list("orders"))

    def active_orders(self):
        """Return orders that are not yet completed."""
        return [o for o in _list("orders") if o.status != "completed"]

    def assign(self, order, rider):
        """Assign ``order`` to ``rider`` and remove it from the pending list.

        Returns:
            The rider.
        """
        rider.add_order(order)
        pending = _list("pending_orders")
        if order in pending:
            pending.remove(order)
        logger.info("Assigned order %d to rider %d", order.id, rider.rider_id)
        return rider

    def dispatch_order(self, order):
        """Assign ``order`` to the best rider.

        Returns:
            The chosen Rider, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("No rider available for order %d", order.id)
            return None
        return self.assign(order, rider)

    def dispatch_pending(self):
        """Try to assign every pending order.

        Returns:
            List of ``(order, rider)`` pairs that were assigned.
        """
        assigned = []
        for order in self.pending_orders():
            rider = self.dispatch_order(order)
            if rider is None:
                break
            assigned.append((order, rider))
        return assigned
