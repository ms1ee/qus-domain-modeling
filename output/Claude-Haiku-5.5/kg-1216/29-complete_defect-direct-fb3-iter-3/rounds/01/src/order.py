"""Order management: rider selection, assignment and the pending queue."""

import logging

import constants as C
import globalvar
from order_model import Order, ORDER_PENDING

logger = logging.getLogger(__name__)


def _manhattan(a, b):
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def find_best_rider_for_order(order):
    """Select the best rider for an order.

    Strategy: closest rider first. Each candidate is scored by its Manhattan
    distance to the restaurant plus a load penalty per already-queued order,
    which balances load between riders. Riders at their order capacity are
    skipped. Ties are broken by rider id.

    Args:
        order: Order to be assigned.

    Returns:
        The chosen Rider, or None if no rider can take the order right now.
    """
    riders = globalvar.get_value("riders", []) or []
    best = None
    best_key = None
    for rider in riders:
        if len(rider.orders) >= C.MAX_ORDERS_PER_RIDER:
            continue
        distance = _manhattan(rider.position(), order.restaurant)
        key = (distance + C.LOAD_PENALTY * len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Creates, assigns and queues orders."""

    def create_order(self, res_pos, cus_pos):
        """Create an order and register it in the global order history.

        Args:
            res_pos: (x, y) restaurant position.
            cus_pos: (x, y) customer position.

        Returns:
            The new Order.

        Raises:
            ValueError: If coordinates are invalid (nothing is stored then).
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        logger.info("order %s created", order.id)
        return order

    def try_assign(self, order):
        """Try to assign an order to the best available rider.

        Args:
            order: Order to assign.

        Returns:
            The rider the order was assigned to, or None.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        logger.info("order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def submit(self, order):
        """Assign a new order, or queue it as pending if no rider is free.

        Args:
            order: Newly created order.

        Returns:
            The assigned Rider, or None if the order was queued.
        """
        rider = self.try_assign(order)
        if rider is None and order.status == ORDER_PENDING:
            globalvar.get_value("pending_orders").append(order)
            logger.info("order %s queued as pending", order.id)
        return rider

    def dispatch_pending(self):
        """Retry assignment for every pending order (oldest first).

        Returns:
            List of orders that were assigned during this call.
        """
        pending = globalvar.get_value("pending_orders")
        assigned = []
        for order in list(pending):
            if self.try_assign(order) is not None:
                pending.remove(order)
                assigned.append(order)
        return assigned
