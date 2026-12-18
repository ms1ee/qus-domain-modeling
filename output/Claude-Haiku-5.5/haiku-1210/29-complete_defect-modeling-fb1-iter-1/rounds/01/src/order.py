"""Order management: rider assignment and order bookkeeping."""

import logging

import globalvar
from order_model import Order

logger = logging.getLogger("dispatch.order")

# Each active order on a rider adds this penalty (in distance units) to its
# score, so work is spread across riders (load balancing) while the closest
# rider is still preferred.
LOAD_PENALTY = 200


def _active_load(rider):
    """Return the number of unfinished orders held by ``rider``."""
    return sum(1 for o in rider.orders if o.status != "completed")


def find_best_rider_for_order(order):
    """Choose the best rider for ``order``.

    The score is the Manhattan distance from the rider to the restaurant plus
    a load penalty per active order. Ties are broken by rider ID.

    Args:
        order: The Order to assign.

    Returns:
        The chosen Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders")
    if not riders:
        return None
    rx, ry = order.res_center

    def score(rider):
        distance = abs(rider.x - rx) + abs(rider.y - ry)
        return (distance + LOAD_PENALTY * _active_load(rider), rider.rider_id)

    return min(riders, key=score)


class OrderManager:
    """Creates, assigns and tracks orders.

    Attributes:
        orders: All orders ever created, in creation order.
        pending: Orders waiting for a rider.
    """

    def __init__(self):
        self.orders = []
        self.pending = []

    def create_order(self, res_pos, cus_pos, tick):
        """Create and register a new order starting at ``tick``."""
        order = Order(res_pos, cus_pos, start_time=tick)
        self.orders.append(order)
        logger.info("order %s created at tick %s", order.id, tick)
        return order

    def assign_order(self, order):
        """Assign ``order`` to the best rider.

        Returns:
            The rider the order was given to, or None (order stays pending).
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            if order not in self.pending:
                self.pending.append(order)
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        if order in self.pending:
            self.pending.remove(order)
        logger.info("order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def assign_pending(self):
        """Try to assign all pending orders.

        Returns:
            List of (order, rider) tuples for orders assigned in this call.
        """
        assigned = []
        for order in list(self.pending):
            rider = self.assign_order(order)
            if rider is not None:
                assigned.append((order, rider))
        return assigned

    def completed_orders(self):
        """Return the list of completed orders."""
        return [o for o in self.orders if o.status == "completed"]

    def get_order(self, order_id):
        """Return the order with ``order_id`` or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None
